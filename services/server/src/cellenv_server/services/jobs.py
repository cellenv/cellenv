"""Jobs: validate (preflight), submit, schedule, run, cancel, collect.

State machine:
    submit --(preflight deny)--> REJECTED
    submit --> QUEUED --(scheduler: device online, culture eligible)--> ASSIGNED
    ASSIGNED --(agent/runner admits)--> RUNNING --> COMPLETED | FAILED | CANCELLED
    ASSIGNED --(agent rejects)--> REJECTED
    QUEUED --(cancel)--> CANCELLED
A failure after a run started is never retried automatically: the run may have changed the culture.

Queued runs are taken in order of their culture's score, health x (1 - the share of today's charge
budget already used), and by arrival time within the same score. Arrival order alone let one culture
that had been worked hard all day keep a device while a rested one waited behind it.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import tarfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from cellenv import JobState, LocalRunner, load_backend, recover_run
from cellenv import layout as layouts
from cellenv.crate import PackageError, export_crate
from cellenv.device import Electrode
from cellenv.film import FilmError, differences, fill, film_from_dict, place, placement_from_dict
from cellenv.templates import REGISTRY
from cellenv_envelope import CultureStore, Policy, evaluate, unknown_key, verify_chain
from cellenv_envelope.audit import is_signed

from .. import __version__
from ..core.config import Settings
from ..core.logging import log
from ..db import Database
from .audit import LabAudit
from .inventory import Inventory, activity_drop, describe_drop
from .policies import Policies, PolicyError
from .security import new_id
from .share import pulse_log, review, verify_run
from .studies import Studies, StudyError
from .users import can

logger = logging.getLogger("cellenv.jobs")
ACTIVE = ("ASSIGNED", "RUNNING")
TERMINAL = ("COMPLETED", "FAILED", "REJECTED", "CANCELLED")

# Reason code -> which parameter fixes it, used to offer one-click fixes (DecisionChip).
FIXABLE = {"AMPLITUDE": "amplitude_ua", "WIDTH": "width_us", "RATE": "iti_s", "CHANNELS": "channels",
           "RUN_BUDGET": "trials"}


def _same_declaration(a, b) -> bool:
    """Whether two declarations say the same thing, whatever order their keys came in.

    Nothing declared on both sides is the same as nothing declared: a lab that has declared no spec for a
    device gets records that agreed with no spec, and those are not stale.
    """
    def canon(d):
        return json.dumps(d, sort_keys=True, separators=(",", ":")) if isinstance(d, dict) else None
    if not a and not b:
        return True
    return canon(a) is not None and canon(a) == canon(b)


def array_at(device: dict, sim=None) -> dict | None:
    """The geometry of a device's array, as it stands for this device right now.

    Where the sites sit comes from the device itself when an agent has read it, and otherwise from the name
    of the array the lab declared or the device reported, which is enough for any of the shapes `cellenv`
    knows. A device nobody can place is answered with nothing: a console draws a list of channel numbers for
    it rather than guessing a grid, and an earlier run keeps whatever was written with it.
    """
    info = device.get("info") or {}
    declared = device.get("declared") or {}
    name = info.get("layout") or declared.get("layout")
    sites = info.get("electrodes")
    if not sites and not name and sim is not None and device.get("driver") == "inproc":
        # The simulator this server runs in its own process: its geometry is not something the server has to
        # be told, it is the array it is about to open.
        got = getattr(sim, "layout", None)
        name = getattr(got, "name", None) or layouts.DEFAULT
    if not sites and isinstance(name, str) and name:
        try:
            found = layouts.get(name)
        except LookupError:
            found = None
        if found is not None:
            sites = [{"channel": e.channel, "x_um": e.x_um, "y_um": e.y_um} for e in found.electrodes]
    if not sites:
        return None
    out = {"electrodes": sites}
    if name:
        out["name"] = name
    pitch = info.get("pitch_um")
    if pitch is not None:
        out["pitch_um"] = pitch
    return out


def _same_answer(was, now) -> bool:
    """Whether a device is still answering what it answered when it was validated.

    The two sides come by different roads: the record holds what the adapter returned, and the handshake
    holds what the agent could put on the wire. A firmware of 2 and one of "2", or (1, 2) and [1, 2] and
    "(1, 2)", are the same device saying the same thing, and a record that stops standing over the road it
    travelled is a device nobody can run on. Anything past that -- a different array, a new firmware -- is
    a real difference and the record stops standing, which is the point of comparing at all.
    """
    def flat(value) -> str:
        if isinstance(value, (list, tuple)):
            return ",".join(flat(v) for v in value)
        if isinstance(value, float):
            return f"{value:g}"
        return ",".join(part.strip(" '\"") for part in str(value).strip("()[] ").split(","))

    return flat(was) == flat(now)


def _device_of(manifest: dict) -> dict:
    """What a result package says about its device, as a dict.

    A manifest is written by whatever adapter and whatever version of cellenv ran the job, including
    adapters whose `info()` answers with a string or nothing at all. Reading it as an object that is only
    sometimes an object is how one odd result stops a device: the error leaves the job in RUNNING, the
    device goes unreachable, and the next job never leaves the queue. Anything that is not a dict here
    tells us nothing, which is what an empty one means.
    """
    device = manifest.get("device")
    return device if isinstance(device, dict) else {}


VALIDATION_SPEC = "cellenv-validation/1"
"""The shape of a validation record, as the template writes it into `validation.json`."""
VALIDATION_TEMPLATE = "validation"
"""The template whose record says a device is inside its spec. A run of it is a check, not an experiment:
it is never part of a study and never counts towards an arm."""


def purpose_of(template: str) -> str:
    """What a job is for. Derived from the template, so no record can disagree with what actually ran."""
    return "validation" if template == VALIDATION_TEMPLATE else "run"


class JobError(ValueError):
    def __init__(self, status: int, message: str, detail: Any = None):
        super().__init__(message)
        self.status, self.detail = status, detail


class EventBus:
    """Live job events for SSE. Thread-safe publish; subscribers are asyncio queues on the app loop."""

    def __init__(self):
        self.loop: asyncio.AbstractEventLoop | None = None
        self._subs: dict[str, set[asyncio.Queue]] = {}

    def subscribe(self, job_id: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=1000)
        self._subs.setdefault(job_id, set()).add(q)
        return q

    def unsubscribe(self, job_id: str, q: asyncio.Queue) -> None:
        self._subs.get(job_id, set()).discard(q)

    def publish(self, job_id: str, event: dict) -> None:
        if self.loop is None:
            return
        def deliver():
            for q in list(self._subs.get(job_id, ())):
                if not q.full():
                    q.put_nowait(event)
        try:
            self.loop.call_soon_threadsafe(deliver)
        except RuntimeError:       # loop closed during shutdown
            pass


def shape_of(spec: dict) -> tuple[dict | None, bool]:
    """The array part of a property's schema, and whether it takes a single channel instead."""
    shape = spec if spec.get("type") == "array" else next(
        (a for a in spec.get("anyOf", []) if a.get("type") == "array"), None)
    one = (spec.get("type") == "integer") or any(a.get("type") == "integer" for a in spec.get("anyOf", []))
    return shape, one and shape is None


def film_fits(template: str, film) -> None:
    """Whether this template has the parameters the film's holes fill, and whether they take channels.

    A film written for one template and submitted against another would otherwise be filled into a
    parameter that does not exist, and refused a step later as a schema error that says nothing about
    the holes. The counts are the template's own: a film with more holes than `channels` accepts is
    refused here, naming them, rather than at the end of a long form.
    """
    tpl = REGISTRY.get(template)
    if tpl is None:
        return
    props = tpl.Config.model_json_schema().get("properties", {})
    roles = {p["param"]: p["role"] for p in (tpl.info().get("channel_params") or [])}
    for param in film.params:
        spec = props.get(param)
        holes = [h for h in film.holes if h.param == param]
        ids = [h.id for h in holes]
        if spec is None:
            raise FilmError(f"template {template} has no {param}, which {len(ids)} of this film's holes fill", ids)
        # A hole says what it is for and a parameter is either stimulated or listened to; the schema
        # cannot tell them apart, so the template says which is which and a hole in the wrong one is
        # refused rather than quietly stimulating where the plan said to listen.
        want = roles.get(param)
        wrong = [h.id for h in holes if want is not None and h.role != want]
        if wrong:
            said = "stimulated" if want == "stim" else "listened to"
            raise FilmError(f"{param} is {said}, and {', '.join(wrong)} is not a {want} hole", wrong)
        shape, one = shape_of(spec)
        if one:
            if len(ids) != 1:
                raise FilmError(f"{param} takes one channel and this film has {len(ids)} holes for it", ids)
            continue
        if shape is None:
            raise FilmError(f"{param} is not a list of channels, so holes cannot fill it", ids)
        most = shape.get("maxItems")
        if most is not None and len(ids) > int(most):
            raise FilmError(f"{param} takes at most {int(most)} channels and this film has {len(ids)} holes "
                            f"for it", ids)


class Jobs:
    def __init__(self, settings: Settings, db: Database, audit: LabAudit, policies: Policies, inventory: Inventory,
                 studies: Studies | None = None):
        self.s, self.db, self.audit, self.policies, self.inv = settings, db, audit, policies, inventory
        self.studies = studies or Studies(db, audit)
        self.store = CultureStore(str(settings.culture_ledger))
        self.bus = EventBus()
        self.sim = load_backend("sim")
        self.send_to_agent: Callable[[str, dict], bool] | None = None    # set by the agent hub
        # Optional admission rule from the embedding app, e.g. device reservations in the hosted product:
        # can_start(job_row, device) -> False keeps the job queued this pass.
        self.can_start: Callable[[dict, dict], bool] | None = None
        self._cancel_flags: dict[str, threading.Event] = {}
        self._threads: dict[str, threading.Thread] = {}
        self._expected_bundles: dict[str, str] = {}                        # run_id -> sha256
        self._wake = asyncio.Event()
        settings.runs_dir.mkdir(parents=True, exist_ok=True)

    # ======================= preflight =======================
    def _resolve(self, req: dict) -> tuple[Any, Any, dict, dict, list[str]]:
        """template class, config, device, culture, spec errors"""
        tpl = REGISTRY.get(req.get("template", ""))
        if tpl is None:
            raise JobError(404, f"unknown template {req.get('template')!r}", {"templates": sorted(REGISTRY)})
        device = self.inv.device(req.get("device") or "sim-01")
        if device is None:
            raise JobError(404, f"unknown device {req.get('device')!r}")
        culture_ref = req.get("culture")
        if culture_ref:
            culture = self.inv.culture(culture_ref)
            if culture is None or culture["device_id"] != device["id"]:
                raise JobError(404, f"culture {culture_ref!r} is not on device {device['name']}")
        else:
            cands = [c for c in self.inv.cultures(device["id"]) if c["status"] == "active"]
            if not cands:
                raise JobError(409, f"device {device['name']} has no active culture", {"code": "NO_ELIGIBLE_CULTURE"})
            culture = cands[0]
        errors: list[str] = []
        cfg = None
        try:
            cfg = tpl.Config(**(req.get("params") or {}))
        except ValidationError as e:
            errors = [f"{'.'.join(str(x) for x in err['loc']) or 'params'}: {err['msg']}" for err in e.errors()]
        except TypeError as e:
            errors = [str(e)]
        return tpl, cfg, device, culture, errors

    def validate(self, req: dict, filmed: bool = False) -> dict:
        # So that a preflight answers what a submission would. `filmed` is for `submit`, which has to keep
        # the film it worked out and so resolves it before calling this; a film is placed once per request.
        req = self._declared_for(req) if filmed else self._filmed(self._measured_not_stated(self._declared_for(req)))
        tpl, cfg, device, culture, errors = self._resolve(req)
        project = req.get("project") or None
        try:
            layers = self.policies.layers(device, project, tpl)
        except PolicyError as e:
            raise JobError(e.status, str(e)) from None
        health = culture["health"] if culture["health"] is not None else 1.0
        out: dict[str, Any] = {
            "template": {"id": tpl.id, "version": tpl.version},
            "device": {"id": device["id"], "name": device["name"], "status": device["status"], "kind": device["kind"]},
            "culture": {"id": culture["id"], "label": culture["label"], "health": culture["health"], "status": culture["status"]},
            "project": project,
            "layers": [{"kind": l.kind, "name": l.name, "digest": l.policy.digest} for l in layers],
            "spec_errors": errors,
        }
        # A preflight of a filmed run answers where the holes landed, so a screen can show the electrodes and
        # the distances before anything is submitted rather than drawing its own guess and hoping they agree.
        if req.get("placement") is not None and req.get("film") is not None:
            out["placement"] = req["placement"]
        if errors:
            out.update(allowed=False, denied=["SPEC_INVALID"], checks=[], estimate=None, budget=None, policy=None, fixes={})
            return out
        schedule = tpl().plan(cfg) or []
        report = evaluate(layers, schedule, culture["id"], health, self.store)
        if culture["status"] != "active":
            ccode = "CULTURE_DEGRADED" if culture["status"] == "degraded" else "CULTURE_UNAVAILABLE"
            report["allowed"] = False
            report["denied"].append(ccode)
            report["checks"].append({"code": ccode, "ok": False, "value": culture["status"], "limit": "active",
                                     "unit": "", "source": ["culture"], "message": f"culture {culture['label']} is {culture['status']}"})
        for h in self.inv.holds(culture["id"], tpl.id)[:1]:
            report["allowed"] = False
            report["denied"].append("TEMPLATE_HELD")
            report["checks"].append({"code": "TEMPLATE_HELD", "ok": False, "value": round(1 - h["post_hz"] / h["pre_hz"], 3),
                                     "limit": self.s.activity_drop_hold, "unit": "", "source": ["culture"], "job_id": h["job_id"],
                                     "message": f"{tpl.id} is held on culture {culture['label']} until an operator releases it: "
                                                f"{describe_drop(h['pre_hz'], h['post_hz'])}, {h['job_id']}"})
        out.update(report)
        out["estimate"]["duration_s"] = round(cfg.estimate_duration_s(), 1)
        out["queue"] = self.queue_estimate(device["id"], culture["id"])
        out["fixes"] = self._fixes(tpl, cfg, report)
        # A preflight answers what a submission would. A device nobody has validated, and a loop shorter
        # than the round trip measured on it, are both refused at submission; a screen that only learns
        # that from the button has told the researcher their run was fine right up until it was not.
        try:
            self._needs_validation({**req, "template": tpl.id}, device)
        except JobError as e:
            code = (e.detail or {}).get("code") if isinstance(e.detail, dict) else None
            code = code or "VALIDATION_REQUIRED"
            wanted = self._decision_interval_ms({**req, "template": tpl.id})
            p99 = (self.validation_for(device) or {}).get("round_trip_p99_ms") if code == "LOOP_TOO_SLOW" else None
            out["allowed"] = False
            out["denied"].append(code)
            out["checks"].append({"code": code, "ok": False, "value": p99, "limit": wanted if p99 is not None else None,
                                  "unit": "ms" if p99 is not None else "", "source": ["device"], "message": str(e)})
        return out

    def _fixes(self, tpl, cfg, report: dict) -> dict:
        """For each failing code, the parameter change that fixes it (None if no single change does)."""
        fixes: dict[str, Any] = {}
        params = cfg.model_dump()
        for c in report["checks"]:
            if c["ok"] or c["code"] not in FIXABLE:
                continue
            name = FIXABLE[c["code"]]
            if name not in params:
                continue
            if c["code"] == "AMPLITUDE":
                fixes["AMPLITUDE"] = {"param": name, "value": round(float(c["limit"]), 3)}
            elif c["code"] == "WIDTH":
                step = c.get("step", 20)
                fixes["WIDTH"] = {"param": name, "value": int(min(c["limit"], max(step, round(params[name] / step) * step)))}
            elif c["code"] == "RATE" and c["limit"]:
                fixes["RATE"] = {"param": name, "value": round(1.0 / c["limit"] + 1e-3, 3)}
            elif c["code"] == "CHANNELS" and c.get("blocked"):
                keep = [ch for ch in params[name] if ch not in c["blocked"]]
                if keep:
                    fixes["CHANNELS"] = {"param": name, "value": keep}
            elif c["code"] == "RUN_BUDGET" and c["value"]:
                per = c["value"] / max(params[name], 1)
                n = int(c["limit"] // per) if per else 0
                if n >= 1:
                    fixes["RUN_BUDGET"] = {"param": name, "value": n}
        return fixes

    # ======================= fair queue =======================
    def culture_scores(self) -> dict[str, float]:
        """Each culture's claim on a device now: health x (1 - the share of today's budget it has used).

        A culture with no health score yet counts as healthy, and one under no daily cap as unused: both
        are what is known, and neither invents a reason to put that culture last."""
        now, out = time.time(), {}
        for c in self.inv.cultures():
            _, cap = self._day_caps(c)
            used = self.store.charge_on(c["id"], now)
            share = min(1.0, used / cap) if cap else 0.0
            health = c["health"] if c["health"] is not None else 1.0
            out[c["id"]] = round(max(0.0, min(1.0, health)) * (1 - share), 6)
        return out

    @staticmethod
    def _fair_key(culture_id: str | None, created_at: float, scores: dict[str, float]) -> tuple[float, float]:
        return (-scores.get(culture_id or "", 1.0), created_at)

    def _fair_order(self, rows: list[dict], scores: dict[str, float]) -> list[dict]:
        return sorted(rows, key=lambda r: self._fair_key(r["culture_id"], r["created_at"], scores))

    def _rest_left(self, culture_id: str | None) -> float:
        if not culture_id:
            return 0.0
        c = self.db.one("SELECT rest_until FROM cultures WHERE id=?", (culture_id,))
        return max(0.0, (c["rest_until"] or 0) - time.time()) if c else 0.0

    def queue_estimate(self, device_id: str, culture_id: str | None = None) -> dict:
        """Where a run submitted on this culture now would land on this device, and how long it would wait."""
        now = time.time()
        rows = self.db.all("SELECT estimate_s, state, started_at, assigned_at, created_at, culture_id FROM jobs "
                           "WHERE device_id=? AND state IN ('QUEUED','ASSIGNED','RUNNING')", (device_id,))
        # The score is part of the answer about this culture, so it is worked out whenever one is named,
        # queue or no queue; without a culture it is only needed to order what is already waiting.
        scores = self.culture_scores() if culture_id or any(r["state"] == "QUEUED" for r in rows) else {}
        mine = self._fair_key(culture_id, now, scores)
        ahead, wait = 0, 0.0
        for r in rows:
            est = r["estimate_s"] or 0
            if r["state"] != "QUEUED":
                began = r["started_at"] or r["assigned_at"] or now
                wait += max(0.0, est - (now - began))
            elif self._fair_key(r["culture_id"], r["created_at"], scores) < mine:
                ahead += 1
                wait += est
        rest = self._rest_left(culture_id)
        return {"position": ahead + 1, "ahead": ahead, "wait_s": round(max(wait, rest), 1), "culture_rest_s": round(rest, 1),
                "score": scores.get(culture_id or "") if culture_id else None}

    # ======================= submit / cancel =======================
    def _under_study(self, req: dict) -> tuple[dict, dict | None]:
        """A run under a preregistered study takes the study's template and parameters, and the arm the
        server gives it. Anything else the request asks for is a deviation, refused and recorded."""
        if not req.get("study"):
            if req.get("arm"):
                raise JobError(400, "arm is only for a run under a study")
            return req, None
        if purpose_of(req.get("template") or "") == "validation":
            raise JobError(400, "a validation is a check on the device, not a run under a study; submit it "
                                "on its own and the runs of the study will point at its record")
        study = self.studies.get(req["study"])
        if study is None:
            raise JobError(404, f"no such study {req['study']!r}")
        # A preregistered arm is a number of runs on a culture, and a replay delivers nothing to one and
        # observes nothing of it: filling an arm from a recording would count yesterday's data twice.
        device = self.inv.device(req.get("device") or "sim-01")
        if device is not None and (device.get("info") or {}).get("backend") == "replay":
            why = (f"device {device['name']} replays a recording, and a study arm is runs on a culture; "
                   "re-analyse a recording as a run of its own, outside the study")
            self.studies.refused(study, why, "REPLAY_DEVICE")
            raise JobError(409, why, {"code": "REPLAY_DEVICE"})
        try:
            plan = self.studies.plan(study, req.get("arm"), req)
        except StudyError as e:
            self.studies.refused(study, str(e), e.code)
            raise JobError(e.status, str(e), {"code": e.code} if e.code else None) from None
        # A study that registered a film gives the film as well: a run under it uses the holes that were
        # registered, laid wherever the operator laid them on this device's own array.
        out = {**req, "template": plan["template"], "params": plan["params"]}
        if plan.get("film"):
            out["film"] = plan["film"]
        return out, plan

    def _filmed(self, req: dict) -> dict:
        """Turn a film into channels, or refuse: the holes decide which electrodes a run touches.

        This runs before the parameters are checked against the template's schema and long before the
        guard sees a pulse, because a filmed run has no channel numbers of its own until the array has been
        read. Everything geometric is settled here, in one place: which electrode each hole sits on, how far
        off it was, and the array that answer was worked out against, which is written with the run so that
        a rig rewired next week cannot change what this run says it did.

        A client works the same thing out to draw it. Where its answer differs from this one the submission
        is refused rather than quietly admitted on other electrodes: the picture somebody approved and the
        run that goes to the culture have to be the same experiment.
        """
        raw = req.get("film")
        if raw is None:
            # A placement without a film measures nothing. It would be written with the run all the same,
            # and read later as where the holes sat, so it is refused rather than kept: a record of a
            # position nobody worked out is worse than no record.
            if req.get("placement") is not None:
                raise JobError(422, "a placement says where a film sat, so it cannot be submitted without one; "
                                    "submit the film too, or leave the placement out",
                               {"code": "PLACEMENT_INVALID", "holes": []})
            return req
        device = self.inv.device(req.get("device") or "sim-01") or {}
        array = array_at(device, self.sim)
        try:
            film = film_from_dict(raw)
            if array is None:
                raise FilmError(f"device {device.get('name') or req.get('device')} does not say where its electrodes "
                                "are, so a film cannot be placed on it; submit the channels instead")
            params = dict(req.get("params") or {})
            # `is not None`, not truth: channel 0 is an electrode like any other, and a run that named it
            # alongside a film would otherwise have been quietly moved to wherever the holes landed.
            named = [p for p in film.params if params.get(p) is not None]
            if named:
                raise FilmError(f"this run carries a film and names {', '.join(named)} as well; a film says which "
                                "electrodes to use, so the channels come from the holes")
            film_fits(req.get("template") or "", film)
            # Read last of the shape checks: a run that named channels beside its film, or whose film the
            # template cannot take, is answered about that rather than about where the film sits.
            spot = placement_from_dict(req.get("placement"), film)
            sites = place(film, spot, [Electrode(int(e["channel"]), float(e["x_um"]), float(e["y_um"]))
                                       for e in array["electrodes"]])
            # A saved run's placement carries the array it was worked out against; sending it back is how a
            # run is repeated, so the array is this server's own answer to give and is not compared.
            mine = differences(sites, (req.get("placement") or {}).get("sites"))
            if mine:
                raise FilmError("the film was drawn on other electrodes than it lands on here: "
                                + "; ".join(why for _, why in mine), [hid for hid, _ in mine if hid])
            # A validation measures the film it was run with, which says nothing about the next film: a run
            # whose holes sit further out than the lab allows is refused here, on its own distances, rather
            # than admitted because some other film once passed on this device.
            limit = float(self.s.film_error_um or 0.0)
            far = [site.id for site in sites if limit and site.error_um > limit]
            if far:
                worst = max(site.error_um for site in sites)
                raise FilmError(f"{', '.join(far)} sits further than {limit:g} um from the electrode it lands on "
                                f"(worst {worst:g} um); move the film or the holes", far)
        except FilmError as e:
            raise JobError(422, str(e), {"code": "PLACEMENT_INVALID", "holes": list(e.holes)}) from None
        spot_out = {**spot.as_dict(), "sites": [s.as_dict() for s in sites], "array": array}
        tpl = REGISTRY.get(req.get("template") or "")
        props = tpl.Config.model_json_schema().get("properties", {}) if tpl else {}
        scalars = [p for p in film.params if shape_of(props.get(p, {}))[1]]
        filled = fill(params, film, sites, scalars)
        # A check that measures the film needs to be told where it sat; a template that does not take a
        # placement is not given one, because an unknown parameter is a submission the schema refuses.
        if "placement" in props:
            filled["placement"] = {k: v for k, v in spot_out.items() if k != "array"}
        return {**req, "params": filled, "film": film.as_dict(), "placement": spot_out}

    def _measured_not_stated(self, req: dict) -> dict:
        """A run never states what a check is supposed to measure.

        `placement` is worked out by the server from the film and the device's own coordinates, and item 2
        of a validation is nothing but those distances held against a limit. A submission that carries its
        own `placement` would therefore grade itself: "every hole sat on its electrode" would be a claim in
        `validation.json` that nobody measured. So a stated one is refused here, in the same way a stated
        declaration is, and a filmed run gets the server's own a step later.
        """
        params = req.get("params") or {}
        if params.get("placement") is None:
            return req
        tpl = REGISTRY.get(req.get("template") or "")
        if tpl is None or "placement" not in tpl.Config.model_json_schema().get("properties", {}):
            return req
        raise JobError(422, "where a film sat is worked out by this server from the device's own coordinates, "
                            "not stated by a submission; submit the film and the placement it was laid at",
                       {"code": "PLACEMENT_INVALID", "holes": []})

    def _declared_for(self, req: dict) -> dict:
        """A validation is measured against what the lab declared, never against what a submission says.

        A researcher who writes the spec their own check is graded on has checked nothing, so the server
        puts the device's declaration in and refuses a submission that brought one of its own. A lab that
        has declared nothing has nothing for the check to compare the device against: on a real device the
        run is refused before it starts (`DECLARATION_REQUIRED`), because item 1 would be unmeasured, the
        verdict `incomplete` whatever came back, and a culture stimulated for an answer nobody can use.
        """
        if purpose_of(req.get("template") or "") != "validation":
            return req
        params = dict(req.get("params") or {})
        device = self.inv.device(req.get("device") or "sim-01") or {}
        declared = device.get("declared")
        came = params.get("declared")
        # The console fills a new submission from the parameters of an earlier run, so a validation run
        # again carries the declaration the server itself put in. That is the lab's own declaration coming
        # back, not a submitter writing one: what is refused is a declaration that differs from it.
        if came is not None and not _same_declaration(came, declared):
            raise JobError(400, "a validation is measured against the spec the lab declared for the device, "
                                "not against one a submission carries; register it with PUT "
                                f"/api/v1/devices/{device.get('name') or req.get('device')}/declaration")
        if declared:
            params["declared"] = declared
        else:
            params.pop("declared", None)
            if self._needs_declaration(device):
                raise JobError(409, f"device {device.get('name') or req.get('device')} has no spec declared, "
                                    "so a validation would measure nothing; register one with PUT "
                                    f"/api/v1/devices/{device.get('name') or req.get('device')}/declaration",
                               {"code": "DECLARATION_REQUIRED"})
        return {**req, "params": params}

    def _needs_declaration(self, device: dict) -> bool:
        """Whether a validation on this device is worth running without a declaration.

        A simulator is wired by definition and a replay delivers nothing, so a check on either is a check
        of this software; a lab that has turned the requirement off has said it decides for itself.
        """
        if device.get("kind") == "sim" or (device.get("info") or {}).get("backend") == "replay":
            return False
        return bool(self.s.require_validation)

    def validation_for(self, device: dict) -> dict | None:
        """The newest validation record that still stands for this device, or None.

        A record stands while the device answers with the same spec it was taken against and the policy it
        was taken under is the one in force: an adapter or a firmware that changed, an array that changed,
        or a different policy are all reasons the measurements no longer describe the device in front of
        us. Nothing expires with time -- how old it is is shown instead, which is the lab's call to make.
        """
        rows = self.db.all(
            "SELECT id, summary, ended_at, policy, manifest, project FROM jobs WHERE device_id=? AND template=?"
            " AND state=? ORDER BY ended_at DESC LIMIT 20",
            (device["id"], VALIDATION_TEMPLATE, "COMPLETED"))
        info = device.get("info") or {}
        for row in rows:
            record = row["summary"] if isinstance(row["summary"], dict) else {}
            if record.get("spec") != VALIDATION_SPEC:
                continue
            # A limit the device did not refuse is read before anything that could retire this record:
            # item 3 asks for a pulse past the ceiling in force then, but a device that delivered one is
            # wired wrong under any ceiling and against any declaration. Changing the policy, or the
            # declaration, and changing it back must not bury that; only a new check can clear it.
            gated = {i["id"]: i.get("verdict") for i in (record.get("items") or []) if i.get("gate")}
            limits_failed = gated.get("limits") == "fail"
            if not self._same_policy(row, device):
                if limits_failed:
                    return None
                continue
            was = record.get("device") or {}
            for field, now_value in (("layout", info.get("layout")),
                                     ("adapter_version", info.get("adapter_version")),
                                     ("firmware", info.get("firmware")),
                                     ("model", info.get("model"))):
                if was.get(field) and now_value and not _same_answer(was[field], now_value):
                    # A device that answers differently than it did is not the one this record describes,
                    # so the record is retired -- except, again, for the limit it failed to refuse. A
                    # firmware stepped up on a rig whose handshake has not been read yet leaves the old
                    # answer on the server, and a failure must not be buried by a field going stale.
                    if limits_failed:
                        return None
                    break
            else:
                # This record was taken against the device as it is now, so it is the one that counts. A
                # check that failed is the newest thing anybody measured on this device: reading past it to
                # an older pass is how a device that has just failed its limits keeps running. A record
                # that measured nothing conclusive decides nothing either way, so the search goes on past
                # it. The round trip is left out of that: it is a time, measured against whatever interval
                # the person who ran the check happened to ask for, and a run that closes no loop does not
                # care. A slow round trip refuses the loops it is too slow for (`LOOP_TOO_SLOW`), not every
                # run on the device, or one strict check would take a whole rig out of service.
                device_side = {k: v for k, v in gated.items() if k != "round_trip"}
                if not _same_declaration(record.get("declared"), device.get("declared")):
                    # The lab has declared something else since, so what this record says about the
                    # declaration -- items 1 and 2 -- was measured against a sentence nobody stands behind
                    # any more, and the search goes on past it. What it measured on the device itself
                    # still holds: a pulse past the ceiling that the device delivered is a fault of the
                    # wiring and not of the sentence, so rewriting the declaration, or writing an old one
                    # back, must not bury it.
                    if limits_failed:
                        return None
                    continue
                if any(v == "fail" for v in device_side.values()):
                    return None
                if not device_side or any(v != "pass" for v in device_side.values()):
                    continue
                files = ((row["manifest"] if isinstance(row["manifest"], dict) else {}).get("files")) or []
                digest = next((f.get("sha256") for f in files if f.get("name") == "validation.json"), None)
                trip = next((i for i in (record.get("items") or []) if i.get("id") == "round_trip"), {})
                return {"job_id": row["id"], "verdict": record.get("verdict") or "pass",
                        "measured_at": row["ended_at"], "digest": digest,
                        "round_trip_p99_ms": trip.get("p99"),
                        "items": [i["id"] for i in (record.get("items") or []) if i.get("gate")]}
        return None

    def _same_policy(self, row: dict, device: dict) -> bool:
        """Whether the limits the validation was taken under are still the limits in force.

        Item 3 of a validation asks for pulses past the policy and expects each to be refused, so what it
        proves is tied to the numbers in force when it ran. A lab that lowers an amplitude ceiling, or a
        device whose own defaults changed, has limits nobody has checked against this device, which is what
        a validation is for. The template envelope is left out of the comparison: it belongs to the run
        being submitted, not to the device.
        """
        was = (row["policy"] if isinstance(row["policy"], dict) else {}).get("site")
        if not was:
            return True                      # a record from before this was written says nothing either way
        try:
            layers = self.policies.layers(device, row.get("project"), None)
            now = layers[0].policy
            for layer in layers[1:]:
                now = now.intersect(layer.policy)
            return Policy.from_dict(was).digest == now.digest
        except Exception:
            return True                      # a policy that cannot be read is not a reason to refuse a run

    def _needs_validation(self, req: dict, device: dict) -> dict | None:
        """A real device may only be run on once it has a validation record that stands.

        A simulator needs none: there is no wiring to be wrong about. A validation run is the check
        itself, so it is not held behind one, and neither is a replay, which delivers nothing and observes
        nothing of a culture.
        """
        if device.get("kind") == "sim" or purpose_of(req.get("template") or "") == "validation":
            return None
        if (device.get("info") or {}).get("backend") == "replay":
            return None
        if not self.s.require_validation:
            return None
        record = self.validation_for(device)
        if record is None:
            raise JobError(409, f"device {device['name']} has no validation that still stands; run the "
                                "validation template on it first", {"code": "VALIDATION_REQUIRED"})
        # A closed loop stimulates on what it just observed, so a record taken without a decision interval,
        # or against a slower one, does not say this device can keep up with this run. The comparison is
        # made against the measurement and not against the verdict the check gave itself.
        wanted = self._decision_interval_ms(req)
        if wanted is not None:
            p99 = record.get("round_trip_p99_ms")
            if p99 is None:
                raise JobError(409, f"this run decides every {wanted:g} ms and the validation of "
                                    f"{device['name']} did not measure the round trip; validate it again",
                               {"code": "VALIDATION_REQUIRED"})
            if float(p99) > float(wanted):
                # A code of its own: the device has a validation and it passed. What it does not have is a
                # round trip short enough for this loop, and validating it again does not make it faster.
                raise JobError(409, f"this run decides every {wanted:g} ms and 99% of the turns measured on "
                                    f"{device['name']} took up to {float(p99):g} ms, so the loop would run "
                                    "late; lengthen the window or run it on a faster device",
                               {"code": "LOOP_TOO_SLOW"})
        return record

    @staticmethod
    def _decision_interval_ms(req: dict) -> float | None:
        """How long one turn of this run's loop has, as the template reads its own parameters."""
        tpl = REGISTRY.get(req.get("template") or "")
        if tpl is None:
            return None
        try:
            return tpl.decides_every_ms(tpl.Config(**(req.get("params") or {})))
        except Exception:
            return None                      # a config that does not validate is rejected on its own terms

    def submit(self, user: dict, req: dict, idempotency_key: str) -> dict:
        if not can(user, "submit"):
            raise JobError(403, "your role cannot submit experiments")
        existing = self.db.one("SELECT id FROM jobs WHERE idempotency_key=?", (idempotency_key,))
        if existing:
            return self.get(existing["id"])
        req, plan = self._under_study(req)
        req = self._filmed(self._measured_not_stated(self._declared_for(req)))
        v = self.validate(req, filmed=True)
        tpl = REGISTRY[v["template"]["id"]]
        layers = self.policies.layers(self.inv.device(v["device"]["id"]), v["project"], None)
        site = layers[0].policy
        for l in layers[1:]:
            site = site.intersect(l.policy)
        # Refuses here, before the job exists: a run on a device nobody has checked is not queued and
        # then rejected, it is never accepted. Which record it ran under is read again at assignment.
        self._needs_validation({**req, "template": v["template"]["id"]},
                               self.inv.device(v["device"]["id"]) or {})
        now = time.time()
        jid = new_id("job")
        allowed = v["allowed"]
        code = None if allowed else ("SPEC_INVALID" if v["spec_errors"] else "SAFETY_ENVELOPE")
        error = None
        if not allowed:
            if v["spec_errors"]:
                error = "SPEC_INVALID: " + "; ".join(v["spec_errors"])
            else:
                bad = [c for c in v["checks"] if not c["ok"]]
                error = "SAFETY_ENVELOPE: " + "; ".join(f"{c['code']}: {c['message']}" for c in bad)
        row = {"id": jid, "template": tpl.id, "template_version": tpl.version, "params": req.get("params") or {},
               "film": req.get("film"), "placement": req.get("placement"),
               "study_id": plan["study"]["id"] if plan else None, "arm": plan["arm"] if plan else None,
               "device_id": v["device"]["id"], "culture_id": v["culture"]["id"], "project": v["project"],
               "state": "QUEUED" if allowed else "REJECTED", "code": code, "error": error,
               "policy": {"site": site.to_dict(), "digest": (v.get("policy") or {}).get("digest"),
                          "layers": v["layers"], "denied": v.get("denied", [])},
               "created_by": user["id"], "idempotency_key": idempotency_key,
               "simulated": 1 if v["device"]["kind"] == "sim" else 0,
               "estimate_s": (v.get("estimate") or {}).get("duration_s"),
               "charge_nc": (v.get("estimate") or {}).get("charge_nc"), "progress": None,
               "cancel_requested": 0, "lease_until": None, "output_dir": None, "summary": None, "manifest": None,
               "created_at": now, "assigned_at": None, "acked_at": None, "started_at": None,
               "ended_at": None if allowed else now, "updated_at": now}
        self.db.insert("jobs", row)
        denied = [c["code"] for c in v.get("checks", []) if not c["ok"]] or (["SPEC_INVALID"] if v["spec_errors"] else [])
        msg = (f"policy {(v.get('policy') or {}).get('digest', '')[:8]} · {len(v.get('checks', []))} items passed" if allowed
               else (error or "")[:300])
        self.audit.append("preflight", "pass" if allowed else "deny", msg, job_id=jid, culture_id=v["culture"]["id"],
                          code=None if allowed else (denied[0] if denied else code), checks=denied)
        if plan:
            self.studies.assigned(plan["study"], plan["arm"], jid, v["culture"]["id"])
        self._event(jid, "state", state=row["state"], code=code)
        if allowed:
            self.kick()
        log(logger, logging.INFO, "job submitted", job=jid, template=tpl.id, state=row["state"])
        return self.get(jid)

    def cancel(self, user: dict, job_id: str, reason: str = "") -> dict:
        job = self.get(job_id)
        if job is None:
            raise JobError(404, "no such job")
        if job["state"] in TERMINAL:
            raise JobError(409, f"job is already {job['state']}")
        if job["created_by"] != user["id"] and user["role"] not in ("admin", "operator"):
            raise JobError(403, "only the submitter or an operator can cancel this job")
        who = f"by {user['name']}" + (f": {reason}" if reason else "")
        if job["state"] == "QUEUED":
            self._finish(job_id, "CANCELLED", "CANCELLED", f"CANCELLED: cancelled while queued {who}")
            self.audit.append("cancel", "record", f"cancelled while queued {who}", job_id=job_id, culture_id=job["culture_id"])
            return self.get(job_id)
        self.db.update("jobs", "id", job_id, cancel_requested=1)
        self.audit.append("cancel", "record", f"stop requested {who}", job_id=job_id, culture_id=job["culture_id"])
        if job_id in self._cancel_flags:
            self._cancel_flags[job_id].set()
        elif self.send_to_agent is not None:
            self.send_to_agent(job["device_id"], {"type": "cancel", "run_id": job_id, "reason": reason or "user request"})
        self._event(job_id, "cancel_requested", by=user["name"])
        return self.get(job_id)

    # ======================= reads =======================
    def get(self, job_id: str) -> dict | None:
        row = self.db.one("SELECT * FROM jobs WHERE id=?", (job_id,))
        return self._view(row) if row else None

    def list(self, *, state: str | None = None, culture: str | None = None, device: str | None = None,
             template: str | None = None, limit: int = 100) -> list[dict]:
        where, args = [], []
        for col, val in (("state", state), ("culture_id", culture), ("device_id", device), ("template", template)):
            if val:
                where.append(f"{col}=?")
                args.append(val)
        w = f"WHERE {' AND '.join(where)}" if where else ""
        return [self._view(r) for r in self.db.all(f"SELECT * FROM jobs {w} ORDER BY created_at DESC LIMIT ?", tuple(args) + (limit,))]

    def events(self, job_id: str, after: int = -1) -> list[dict]:
        return self.db.all("SELECT seq, ts, kind, data FROM job_events WHERE job_id=? AND seq>? ORDER BY seq", (job_id, after))

    def _view(self, row: dict) -> dict:
        row = dict(row)
        row.pop("idempotency_key", None)
        dev = self.db.one("SELECT name, kind FROM devices WHERE id=?", (row["device_id"],)) if row["device_id"] else None
        cul = self.db.one("SELECT label FROM cultures WHERE id=?", (row["culture_id"],)) if row["culture_id"] else None
        row["device_name"] = dev["name"] if dev else None
        row["culture_label"] = cul["label"] if cul else None
        row["simulated"] = bool(row["simulated"])
        row["cancel_requested"] = bool(row["cancel_requested"])
        pol = row.get("policy") or {}
        row["policy"] = {k: pol.get(k) for k in ("digest", "layers", "denied")}
        if row["state"] == "QUEUED":
            row["queue"] = self._position(row)
        return row

    def _position(self, row: dict) -> dict:
        """This queued run's place on its device, in the order the scheduler will take them."""
        rows = self.db.all("SELECT id, estimate_s, state, started_at, assigned_at, created_at, culture_id FROM jobs "
                           "WHERE device_id=? AND state IN ('QUEUED','ASSIGNED','RUNNING')", (row["device_id"],))
        scores = self.culture_scores()
        now = time.time()
        running = [r for r in rows if r["state"] != "QUEUED"]
        queued = self._fair_order([r for r in rows if r["state"] == "QUEUED"], scores)
        wait, pos = 0.0, 1
        for r in running + queued:
            if r["id"] == row["id"]:
                break
            est = r["estimate_s"] or 0
            if r["state"] == "QUEUED":
                pos += 1
                wait += est
            else:
                wait += max(0.0, est - (now - (r["started_at"] or r["assigned_at"] or now)))
        rest = self._rest_left(row["culture_id"])
        return {"position": pos, "wait_s": round(max(wait, rest), 1), "culture_rest_s": round(rest, 1),
                "score": scores.get(row["culture_id"] or ""),
                "held": bool(self.inv.holds(row["culture_id"], row["template"]))}

    # ======================= events =======================
    def _event(self, job_id: str, kind: str, **data) -> dict:
        with self.db.lock:
            last = self.db.one("SELECT MAX(seq) AS m FROM job_events WHERE job_id=?", (job_id,))
            seq = 0 if last is None or last["m"] is None else last["m"] + 1
            ev = {"job_id": job_id, "seq": seq, "ts": round(time.time(), 3), "kind": kind, "data": data}
            self.db.insert("job_events", ev)
        self.bus.publish(job_id, {k: ev[k] for k in ("seq", "ts", "kind", "data")})
        return ev

    def on_run_event(self, job_id: str, event: dict) -> None:
        """An event from a running template (inproc thread or agent)."""
        kind = event.get("kind", "event")
        if kind == "progress":
            self.db.update("jobs", "id", job_id, progress={k: event.get(k) for k in ("phase", "done", "total")})
        self._event(job_id, kind, **{k: v for k, v in event.items() if k != "kind"})

    # ======================= scheduling =======================
    def kick(self) -> None:
        if self.bus.loop is not None:
            self.bus.loop.call_soon_threadsafe(self._wake.set)

    async def scheduler(self) -> None:
        """Every second (or when woken): assign queued jobs, then run the watchdog."""
        while True:
            try:
                self.schedule_once()
                self.watchdog()
            except Exception:
                logger.exception("scheduler pass failed")
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=1.0)
            except TimeoutError:
                pass
            self._wake.clear()

    def schedule_once(self) -> None:
        busy_devices = {r["device_id"] for r in self.db.all("SELECT device_id FROM jobs WHERE state IN ('ASSIGNED','RUNNING')")}
        busy_cultures = {r["culture_id"] for r in self.db.all("SELECT culture_id FROM jobs WHERE state IN ('ASSIGNED','RUNNING')")}
        now = time.time()
        queued = self.db.all("SELECT * FROM jobs WHERE state='QUEUED'")
        if not queued:
            return
        scores = self.culture_scores()
        for job in self._fair_order(queued, scores):
            if job["device_id"] in busy_devices:
                continue
            dev = self.inv.device(job["device_id"])
            if dev is None or dev["status"] != "online":
                continue
            cul = self.inv.culture(job["culture_id"])
            if cul is None or cul["status"] != "active" or cul["rest_until"] > now or cul["id"] in busy_cultures:
                continue
            if self.inv.holds(cul["id"], job["template"]):
                continue                                    # until an operator releases it
            tpl = REGISTRY.get(job["template"])
            if tpl is None or tpl.version != job["template_version"]:
                self._finish(job["id"], "FAILED", "TEMPLATE_CHANGED",
                             f"TEMPLATE_CHANGED: submitted for {job['template']}@{job['template_version']}, server has "
                             f"{tpl.version if tpl else 'none'}")
                continue
            if dev["driver"] == "agent" and (dev.get("templates") or {}).get(tpl.id) != tpl.version:
                continue                                    # that agent cannot run this template version yet
            if self.can_start is not None and not self.can_start(job, dev):
                continue
            # A film was turned into channel numbers when it was submitted. If the rig has been rewired
            # since, those numbers point somewhere else, so the run stops here rather than stimulating a
            # place nobody chose. Nothing is recalculated quietly: the film is placed again by a person.
            if job.get("film") and self._array_moved(job, dev):
                self._finish(job["id"], "FAILED", "ARRAY_CHANGED",
                             "ARRAY_CHANGED: this device's electrodes are not where they were when the film "
                             "was placed; place the film again and submit")
                continue
            lease = now + (job["estimate_s"] or 60) * self.s.lease_factor + 30
            self.db.update("jobs", "id", job["id"], state="ASSIGNED", assigned_at=now, lease_until=lease,
                           provenance=self.provenance(job, dev, cul, now))
            self.audit.append("assign", "record", f"assigned to {dev['name']}", job_id=job["id"], culture_id=cul["id"],
                              device=dev["name"], lease_until=round(lease), culture_score=scores.get(cul["id"]))
            self._event(job["id"], "state", state="ASSIGNED", device=dev["name"])
            busy_devices.add(dev["id"])
            busy_cultures.add(cul["id"])
            if dev["driver"] == "inproc":
                self._start_inproc(job, cul)
            elif not self._assign_agent(job, dev, cul, lease):
                self.db.update("jobs", "id", job["id"], state="QUEUED", assigned_at=None, lease_until=None)

    def _array_moved(self, job: dict, dev: dict) -> bool:
        """Whether this device's electrodes have moved since a filmed run was submitted.

        Only the positions count. A device that has stopped saying where its electrodes are has moved them
        as far as a film is concerned, because there is nothing left to check the channel numbers against.
        """
        was = ((job.get("placement") or {}).get("array") or {}).get("electrodes")
        now = (array_at(dev, self.sim) or {}).get("electrodes")
        if not was or not now:
            return True
        def flat(sites):
            return [(int(e["channel"]), round(float(e["x_um"]), 3), round(float(e["y_um"]), 3)) for e in sites]
        return flat(was) != flat(now)

    def provenance(self, job: dict, dev: dict, cul: dict, now: float) -> dict:
        """What research analysis needs on every run, fixed at assignment."""
        plated = cul.get("plated_at")
        info = dev.get("info") or {}
        validation = None if dev.get("kind") == "sim" else self.validation_for(dev)
        return {
            "culture": {"id": cul["id"], "label": cul["label"], "health": cul["health"],
                        "div_days": round((now - plated) / 86400, 2) if plated else None,
                        "description": cul["description"]},
            "stimulation_before_nc": {"today": round(self.store.charge_on(cul["id"], now), 3),
                                      "yesterday": round(self.store.charge_on(cul["id"], now - 86400), 3)},
            "device": {"id": dev["id"], "name": dev["name"], "kind": dev.get("kind"), "driver": dev.get("driver"),
                       "backend": info.get("backend"), "agent_version": dev.get("agent_version"),
                       # Where the sites sat when this run was assigned. A rig that is rewired, or a lab that
                       # edits its own spec file, moves the geometry under every earlier run; a finished run
                       # is drawn from what is written here, and never from the device as it is today.
                       **({"array": array} if (array := array_at(dev, self.sim)) else {})},
            "template": {"id": job["template"], "version": job["template_version"]},
            "policy_digest": (job.get("policy") or {}).get("digest"),
            "purpose": purpose_of(job["template"]),
            # Which check says this device was inside its spec, read as the run is assigned: a reader of
            # the run can go to that job and see the measurements for themselves.
            **({"validation": validation} if validation else {}),
            **({"study": {"id": job["study_id"], "arm": job["arm"],
                          "digest": (self.studies.get(job["study_id"]) or {}).get("digest")}}
               if job.get("study_id") else {}),
            "server_version": __version__,
        }

    def assign_message(self, job: dict, cul: dict, lease: float) -> dict:
        return {"type": "assign", "run_id": job["id"], "job_id": job["id"], "template": job["template"],
                "version": job["template_version"], "params": job["params"], "culture_id": cul["id"],
                "health": cul["health"] if cul["health"] is not None else 1.0, "policy": job["policy"]["site"],
                "lease_until": lease, **({"culture": cul["description"]} if cul["description"] else {})}

    def _assign_agent(self, job: dict, dev: dict, cul: dict, lease: float) -> bool:
        return bool(self.send_to_agent and self.send_to_agent(dev["id"], self.assign_message(job, cul, lease)))

    def _start_inproc(self, job: dict, cul: dict) -> None:
        flag = threading.Event()
        self._cancel_flags[job["id"]] = flag
        t = threading.Thread(target=self._run_inproc, args=(job, cul, flag), name=f"run-{job['id']}", daemon=True)
        self._threads[job["id"]] = t
        t.start()

    def _run_inproc(self, job: dict, cul: dict, flag: threading.Event) -> None:
        jid = job["id"]
        try:
            tpl = REGISTRY[job["template"]]
            runner = LocalRunner(self.sim, out_root=str(self.s.runs_dir), policy=Policy.from_dict(job["policy"]["site"]),
                                 culture_id=cul["id"], health=cul["health"] if cul["health"] is not None else 1.0,
                                 store=self.store, audit_key=self.s.audit_key_bytes, culture_info=cul["description"],
                                 max_stop_s=self.s.max_stop_s)
            run = runner.submit(tpl, **job["params"])          # the runner's own check, as an agent would do
            run.id = jid
            if run.state == JobState.REJECTED:
                code, _, reason = (run.error or "").partition(": ")
                self.on_reject(jid, code, reason)
                return
            runner.queue.clear()
            self.on_ack(jid)
            lease = job["lease_until"] or (time.time() + 3600)

            def should_stop():
                if flag.is_set():
                    return True
                return "LEASE_EXPIRED: the lease ended before the run finished" if time.time() > lease else False

            runner.run_one(run, on_event=lambda e: self.on_run_event(jid, e), should_stop=should_stop)
            manifest = json.loads((Path(run.output_dir) / "manifest.json").read_text())
            self.on_complete(jid, run.state.value, run.error, run.summary, manifest, run.output_dir, charge_counted=True)
        except Exception as e:                                  # never leave a job RUNNING after a crash
            logger.exception("inproc run %s crashed", jid)
            self._finish(jid, "FAILED", "INTERNAL", f"INTERNAL: {type(e).__name__}: {e}")
        finally:
            self._cancel_flags.pop(jid, None)
            self._threads.pop(jid, None)
            self.kick()

    # ======================= run lifecycle (shared by inproc and agents) =======================
    def on_ack(self, job_id: str) -> None:
        job = self.get(job_id)
        if job is None or job["state"] != "ASSIGNED":
            return
        now = time.time()
        self.db.update("jobs", "id", job_id, state="RUNNING", acked_at=now, started_at=now)
        self.audit.append("admit", "pass", f"device check passed on {job['device_name']}", job_id=job_id,
                          culture_id=job["culture_id"])
        self._event(job_id, "state", state="RUNNING")

    def on_reject(self, job_id: str, code: str, reason: str) -> None:
        job = self.get(job_id)
        if job is None or job["state"] not in ACTIVE:
            return
        # A run the agent gave back before it started it was not refused on what the device is: the audit line
        # says what happened to it, because "device check refused" reads as a safety finding to whoever audits.
        said = ("run given back: " if code in ("CANCELLED", "LEASE_EXPIRED") else "device check refused: ")
        self.audit.append("admit", "deny", f"{said}{code}: {reason}"[:300], job_id=job_id,
                          culture_id=job["culture_id"], code=code)
        if code == "BUSY":
            self.db.update("jobs", "id", job_id, state="QUEUED", assigned_at=None, lease_until=None)
            return
        # A run called off, or one whose lease ended, before the agent started it is not a refusal: nobody
        # found anything wrong with it. It ends as what happened to it, so an operator is not told to check
        # the device's limits over a run they stopped themselves.
        if code in ("CANCELLED", "LEASE_EXPIRED"):
            self._finish(job_id, "CANCELLED", code, f"{code}: {reason}")
            return
        # Design doc: the device side refused it -> HW_REJECTED; the agent's own code stays in the message.
        # A signature the agent could not check is not a safety refusal but a key that does not match, and that is
        # for an operator to fix, so it keeps its own code.
        kept = code if code == "SIGNATURE_INVALID" else "HW_REJECTED"
        self._finish(job_id, "REJECTED", kept, f"{code}: {reason}")

    def expect_bundle(self, job_id: str, sha256: str) -> str:
        self._expected_bundles[job_id] = sha256
        return f"/agent/v1/runs/{job_id}/bundle"

    def receive_bundle(self, device_id: str, job_id: str, data: bytes) -> None:
        job = self.db.one("SELECT * FROM jobs WHERE id=?", (job_id,))
        if job is None or job["device_id"] != device_id:
            raise JobError(404, "no such run for this device")
        want = self._expected_bundles.get(job_id)
        got = hashlib.sha256(data).hexdigest()
        if want and got != want:
            raise JobError(422, f"bundle sha256 {got[:12]} does not match {want[:12]}")
        out = self.s.runs_dir / f"{job['template']}-{job_id}"
        out.mkdir(parents=True, exist_ok=True)
        tmp = out / ".bundle.tar.gz"
        tmp.write_bytes(data)
        with tarfile.open(tmp) as tar:
            tar.extractall(out, filter="data")              # refuses absolute paths and ../ members
        tmp.unlink()
        self.db.update("jobs", "id", job_id, output_dir=str(out))

    def on_complete(self, job_id: str, state: str, error: str | None, summary: dict | None, manifest: dict,
                    output_dir: str | None = None, charge_counted: bool = False) -> bool:
        """Returns False if the result cannot be accepted yet (bundle missing)."""
        job = self.db.one("SELECT * FROM jobs WHERE id=?", (job_id,))
        if job is None:
            return True
        if job["state"] in TERMINAL:
            return True                                         # duplicate after a reconnect
        out = Path(output_dir or job["output_dir"] or "")
        if not output_dir and not job["output_dir"]:
            return False
        code = None if state == "COMPLETED" else (error or "").split(":", 1)[0] or state
        # 1. every file the manifest lists is there and unchanged
        for f in manifest.get("files", []):
            p = out / f["name"]
            if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != f["sha256"]:
                state, code, error = "FAILED", "RESULT_CORRUPT", f"RESULT_CORRUPT: {f['name']} missing or changed"
                break
        # 2. the per-pulse audit chain is intact (and signed, if this lab signs)
        audit_file = out / "audit.jsonl"
        head = None
        if audit_file.exists():
            entries = [json.loads(line) for line in audit_file.read_text().splitlines() if line.strip()]
            keys = self.s.audit_keys if entries and is_signed(entries[0]) else []
            bad = verify_chain(entries, keys, (manifest.get("safety") or {}).get("audit_head"))
            head = entries[-1]["hash"] if entries else None
            if bad is not None:
                missing = unknown_key(entries[bad], keys) if keys and bad < len(entries) else None
                state, code, error = "FAILED", "AUDIT_BROKEN", f"AUDIT_BROKEN: per-pulse audit chain breaks at seq {bad}" + (
                    f": signed with key {missing}, which is not in CELLENV_AUDIT_VERIFY_KEYS" if missing else "")
        # A replay hands back a recording: nothing was observed of the culture now and nothing was
        # delivered to it, so what the windows say is the recorded device's past and not this culture's
        # present. It must not move the culture's health, its rest, or a hold on a template.
        replayed = _device_of(manifest).get("backend") == "replay"
        # 3. the activity it left behind, before the job ends and the next one on this culture can start
        drop = None
        if state == "COMPLETED" and not replayed:
            try:
                pre, post = (self._baseline(out / f"baseline_{when}.json") for when in ("pre", "post"))
                drop = activity_drop(pre, post)
            except (KeyError, TypeError, ValueError) as e:
                state, code = "FAILED", "RESULT_CORRUPT"
                error = f"RESULT_CORRUPT: the activity before and after the run cannot be read ({type(e).__name__}: {e})"
        tpl = REGISTRY.get(job["template"])
        held = drop is not None and drop > self.s.activity_drop_hold and (tpl is None or tpl.stimulates)
        if held:
            self.inv.hold(job["culture_id"], job["template"], job_id, pre["mean_rate_hz"], post["mean_rate_hz"])
            self._event(job_id, "hold", template=job["template"], drop=round(drop, 3))
        # The submission check reads the device's own account of itself, which a device that has never
        # connected has not given yet: such a device can be named in a study arm and only turn out to be a
        # replay when its result arrives. The run keeps its data and leaves the study, rather than filling
        # an arm with a recording of a day that is already in it.
        if replayed and job.get("study_id"):
            study = self.studies.get(job["study_id"])
            why = (f"the result says this run replayed a recording ({_device_of(manifest).get('source') or 'a file'}), "
                   "and a study arm is runs on a culture, so it was taken out of the study")
            if study is not None:
                self.studies.refused(study, why, "REPLAY_DEVICE")
            # The provenance was fixed at assignment and says the study there too; a reader of the run
            # must not find a study in it that the study no longer counts.
            prov = {k: v for k, v in (job.get("provenance") or {}).items() if k != "study"}
            self.db.update("jobs", "id", job_id, study_id=None, arm=None, provenance=prov)
            self._event(job_id, "study_removed", code="REPLAY_DEVICE", why=why)
            job = {**job, "study_id": None, "arm": None}
        charge = float(manifest.get("total_charge_nc") or 0)
        if not charge_counted and charge:
            self.store.add(job["culture_id"], time.time(), charge)   # agents keep their own ledger; mirror it here
        # the device says whether the data is simulated (an agent on a simulator backend is still simulated)
        simulated = 1 if manifest.get("simulated") or job["simulated"] else 0
        self.db.update("jobs", "id", job_id, summary=summary, manifest=manifest, output_dir=str(out), charge_nc=charge,
                       simulated=simulated)
        self._finish(job_id, state, code, error)
        self.audit.append("result", "pass" if state == "COMPLETED" else ("record" if state == "CANCELLED" else "deny"),
                          f"{state.lower()}, manifest saved" + (f" ({error[:120]})" if error else ""),
                          job_id=job_id, culture_id=job["culture_id"], code=code, audit_head=head,
                          charge_nc=round(charge, 3), denied_pulses=(manifest.get("safety") or {}).get("denied"))
        self._after_run(job, state, summary, out, replayed=replayed)
        return True

    @staticmethod
    def _baseline(path: Path) -> dict | None:
        return json.loads(path.read_text()) if path.exists() else None

    def _run_channel_count(self, out: Path) -> int | None:
        """How many channels the device had during this run, as its result package records it."""
        try:
            manifest = self._baseline(out / "manifest.json") or {}
            count = int(_device_of(manifest).get("channel_count") or 0)
        except (OSError, AttributeError, TypeError, ValueError, OverflowError, json.JSONDecodeError):
            return None                      # somebody else's adapter wrote it; it is not ours to trust
        return count if count > 0 else None

    def _after_run(self, job: dict, state: str, summary: dict | None, out: Path,
                   replayed: bool = False) -> None:
        cul = self.inv.culture(job["culture_id"])
        dev = self.inv.device(job["device_id"])
        if cul is None or dev is None:
            return
        if replayed:
            # See the note where `replayed` is read: a recording played back is not a look at the culture,
            # so its health, its rest and its holds are left exactly as they were.
            return
        if dev["kind"] != "sim":
            self.db.update("cultures", "id", cul["id"], rest_until=time.time() + self.s.rest_s_hardware)
        if state != "COMPLETED":
            return
        baseline = None
        for name in ("baseline_post.json", "baseline_pre.json"):
            baseline = self._baseline(out / name)
            if baseline:
                break
        if baseline is None and job["template"] == "baseline":
            baseline = summary
        responsiveness = (summary or {}).get("response_probability")
        # The array the run was actually on, from the run's own package. What the agent reports at
        # handshake is its safety policy's channel count, which is 64 by default and says nothing about a
        # 32 site shank or a 256 site array: dividing by it made a shank of 32 live channels look like
        # half a culture, and a dense array look healthy with three quarters of it silent.
        counted = self._run_channel_count(out)
        if counted:
            self.inv.record_device_channels(dev["id"], counted)
        info = dev.get("info") or {}
        channel_count = counted or info.get("device_channel_count") or info.get("channel_count") or 64
        sample = self.inv.record_health(cul["id"], job["id"], channel_count, baseline, responsiveness)
        if sample:
            self._event(job["id"], "health", health=sample["health"])

    def _finish(self, job_id: str, state: str, code: str | None, error: str | None) -> None:
        self.db.update("jobs", "id", job_id, state=state, code=code, error=error, ended_at=time.time())
        self._event(job_id, "state", state=state, code=code, error=error)
        log(logger, logging.INFO, "job finished", job=job_id, state=state, code=code)

    # ======================= failure handling =======================
    def recover(self) -> None:
        """On start: in-process runs died with the old process; agent runs may still finish and report."""
        for job in self.db.all("SELECT j.id, j.state, j.template, d.driver FROM jobs j JOIN devices d ON d.id=j.device_id "
                               "WHERE j.state IN ('ASSIGNED','RUNNING')"):
            if job["driver"] == "inproc":
                if self._recover_result(job):
                    continue
                self._finish(job["id"], "FAILED", "INTERRUPTED", "INTERRUPTED: the server stopped during the run")
                self.audit.append("result", "deny", "interrupted by a server restart", job_id=job["id"], code="INTERRUPTED")

    def _recover_result(self, job: dict) -> bool:
        """Close the run folder the old process left, so what was delivered is on the job. False if there is none."""
        out = self.s.runs_dir / f"{job['template']}-{job['id']}"
        try:
            manifest = recover_run(out)
            result = json.loads((out / "cellenv_result.json").read_text())
            return self.on_complete(job["id"], result["state"], result["error"], result["summary"], manifest, str(out),
                                    charge_counted=True)
        except FileNotFoundError:                   # it had not started, or died after the manifest
            return False
        except Exception:
            logger.exception("cannot recover the result of %s", job["id"])
            return False

    def watchdog(self) -> None:
        now = time.time()
        for job in self.db.all("SELECT j.*, d.driver, d.last_seen FROM jobs j JOIN devices d ON d.id=j.device_id "
                               "WHERE j.state IN ('ASSIGNED','RUNNING') AND d.driver='agent'"):
            silent = now - (job["last_seen"] or job["assigned_at"] or now)
            if job["state"] == "ASSIGNED" and job["device_id"] not in self.inv.connected and silent > self.s.unreachable_after_s:
                # never started: safe to hand it back to the queue
                self.db.update("jobs", "id", job["id"], state="QUEUED", assigned_at=None, lease_until=None)
                self._event(job["id"], "state", state="QUEUED", note="device unreachable before start")
            elif silent > self.s.agent_lost_after_s:
                self._finish(job["id"], "FAILED", "AGENT_LOST",
                             f"AGENT_LOST: no word from the device agent for {int(silent // 60)} min")
                self.audit.append("result", "deny", "device agent lost", job_id=job["id"], culture_id=job["culture_id"],
                                  code="AGENT_LOST")

    def shutdown(self, timeout: float = 25.0) -> None:
        """Ask running in-process jobs to stop at the next boundary, then wait for them to write results."""
        for flag in list(self._cancel_flags.values()):
            flag.set()
        deadline = time.time() + timeout
        for t in list(self._threads.values()):
            t.join(max(0.0, deadline - time.time()))

    # ======================= results =======================
    def results(self, job_id: str) -> dict:
        job = self.get(job_id)
        if job is None:
            raise JobError(404, "no such job")
        out = Path(job["output_dir"]) if job["output_dir"] else None
        def read(name):
            if out is None or not (out / name).exists():
                return None
            return json.loads((out / name).read_text())
        params = job["params"]
        stim_channels = params.get("channels") or params.get("input_channels") or []
        summary = job["summary"] or {}
        heat = summary.get("mean_per_channel")
        heat_kind = "evoked_spikes_per_trial"
        post = read("baseline_post.json")
        if heat is None:
            src = post or summary
            heat = (src or {}).get("per_channel_hz")
            heat_kind = "spikes_per_s"
        trials = [e["data"].get("spikes") for e in self.events(job_id) if e["kind"] == "trial"]
        # The film and where it sat come with the earlier run too: two runs of one film are compared hole by
        # hole, and the electrodes a hole landed on can differ between them without either being wrong.
        prev = self.db.one("SELECT id, summary, created_at, film, placement FROM jobs WHERE template=? AND culture_id=? "
                           "AND state='COMPLETED' AND created_at<? ORDER BY created_at DESC LIMIT 1",
                           (job["template"], job["culture_id"], job["created_at"]))
        prev_trials = [e["data"].get("spikes") for e in self.events(prev["id"]) if e["kind"] == "trial"] if prev else []
        audit_rows = self.db.all("SELECT seq, stage, decision, code, message, ts FROM audit WHERE job_id=? ORDER BY seq", (job_id,))
        return {"job": job, "summary": job["summary"], "manifest": job["manifest"], "baseline_pre": read("baseline_pre.json"),
                "baseline_post": post, "heat": {"values": heat, "kind": heat_kind, "stim_channels": stim_channels},
                "trials": trials, "previous": {"id": prev["id"], "summary": prev["summary"], "trials": prev_trials,
                                               "film": prev["film"], "placement": prev["placement"]} if prev else None,
                "audit": audit_rows, "job_chain": self.verify_job_chain(job_id)}

    def verify_job_chain(self, job_id: str) -> dict | None:
        job = self.db.one("SELECT output_dir, manifest FROM jobs WHERE id=?", (job_id,))
        if not job or not job["output_dir"]:
            return None
        p = Path(job["output_dir"]) / "audit.jsonl"
        if not p.exists():
            return None
        entries = [json.loads(line) for line in p.read_text().splitlines() if line.strip()]
        signed = bool(entries) and is_signed(entries[0])
        bad = verify_run(entries, self.s.audit_keys, ((job["manifest"] or {}).get("safety") or {}).get("audit_head"),
                         self.audit.run_head(job_id))
        return {"ok": bad is None, "broken_at": bad, "entries": len(entries), "signed": signed,
                "head": entries[-1]["hash"] if entries else None,
                "allowed": sum(1 for e in entries if e.get("kind") == "stim"),
                "denied": sum(1 for e in entries if e.get("kind") == "deny")}

    def result_file(self, job_id: str, name: str) -> Path:
        job = self.db.one("SELECT output_dir FROM jobs WHERE id=?", (job_id,))
        if not job or not job["output_dir"]:
            raise JobError(404, "this job has no result files")
        base = Path(job["output_dir"]).resolve()
        p = (base / name).resolve()
        if p.parent != base or not p.is_file():
            raise JobError(404, "no such file")
        return p

    # ======================= sharing =======================
    def _finished(self, job_id: str) -> tuple[dict, Path]:
        job = self.get(job_id)
        if job is None:
            raise JobError(404, "no such job")
        if not job["output_dir"] or not job["manifest"]:
            raise JobError(409, "this job has no result to share")
        return job, Path(job["output_dir"])

    def share_review(self, job_id: str) -> dict:
        job, out = self._finished(job_id)
        return review(out, job["manifest"], self.s.audit_keys, self.audit.run_head(job_id))

    def pulses(self, job_id: str) -> dict:
        """The run's pulses with the limits they were held to. `day_before_nc` is what the culture's earlier runs of the
        same UTC day were admitted; null when one of them has no result to say, or this run went past midnight."""
        job, out = self._finished(job_id)
        try:
            log = pulse_log(out)
        except (ValueError, KeyError) as e:
            raise JobError(409, f"this run's audit log or policy cannot be read: {e}") from None
        start = job["started_at"]
        before = None
        if start is not None and start // 86400 == (job["ended_at"] or start) // 86400:
            rows = self.db.all("SELECT manifest FROM jobs WHERE culture_id=? AND started_at>=? AND started_at<? AND id<>?",
                               (job["culture_id"], start // 86400 * 86400, start, job_id))
            charges = [(r["manifest"] or {}).get("total_charge_nc") for r in rows]
            before = None if None in charges else round(sum(charges), 4)
        return {"job_id": job_id, "day_before_nc": before, **log}

    def export_crate(self, job_id: str, dest: Path, license: str | None, authors: list[str]) -> str:
        """Write the run as an RO-Crate zip at `dest` and return the name to give it. A result that does not hold up
        is not exported, whoever asks."""
        job, out = self._finished(job_id)
        problems = review(out, job["manifest"], self.s.audit_keys, self.audit.run_head(job_id))["problems"]
        if problems:
            raise JobError(409, "this result does not match its own records and is not exported: " + "; ".join(problems))
        try:
            export_crate(out, dest, license=license or None, authors=[a for a in authors if a.strip()])
        except PackageError as e:
            raise JobError(409, str(e)) from None
        except ValueError as e:
            raise JobError(422, str(e)) from None
        return f"{job_id}{'-SIMULATED' if job['simulated'] else ''}.crate.zip"

    # ======================= dashboard =======================
    def _day_caps(self, culture: dict) -> tuple[float | None, float | None]:
        """The daily charge cap now under the device and lab policies: at full health, and at this culture's."""
        try:
            layers = self.policies.layers(self.inv.device(culture["device_id"]), None, None)
        except PolicyError:
            return None, None
        eff = layers[0].policy
        for layer in layers[1:]:
            eff = eff.intersect(layer.policy)
        health = culture["health"] if culture["health"] is not None else 1.0
        return eff.max_charge_per_culture_day_nc, eff.scaled(health).max_charge_per_culture_day_nc

    def timeline(self, culture_ref: str, days: int = 14) -> dict:
        """What a culture has been through, one entry per UTC day, which is the day the daily budget counts by.

        `charge_nc` is what the budget counted. A past day's cap is the one recorded with that day's last run
        (its policy, and the health it was given); a day without a run has none on record, so it is null and not
        today's cap projected back."""
        c = self.inv.culture(culture_ref)
        if c is None:
            raise JobError(404, "no such culture")
        now = time.time()
        today = int(now // 86400)
        first = max(today - days + 1, int(c["created_at"] // 86400))
        entries = {d: {"day": time.strftime("%Y-%m-%d", time.gmtime(d * 86400)), "charge_nc":
                       round(self.store.charge_on(c["id"], d * 86400), 3), "cap_nc": None, "full_cap_nc": None,
                       "health": None, "runs": []} for d in range(first, today + 1)}
        for s in self.db.all("SELECT ts, health FROM health_samples WHERE culture_id=? AND ts>=? AND ts<? ORDER BY ts",
                             (c["id"], first * 86400, (today + 1) * 86400)):
            entries[int(s["ts"] // 86400)]["health"] = s["health"]
        for j in self.db.all("SELECT * FROM jobs WHERE culture_id=? AND started_at>=? AND started_at<? "
                             "ORDER BY started_at", (c["id"], first * 86400, (today + 1) * 86400)):
            entry = entries[int(j["started_at"] // 86400)]
            entry["runs"].append(self._timeline_run(j))
            policy = Policy.from_dict(j["policy"]["site"])
            health = ((j["provenance"] or {}).get("culture") or {}).get("health")
            entry["full_cap_nc"] = policy.max_charge_per_culture_day_nc
            entry["cap_nc"] = policy.scaled(health if health is not None else 1.0).max_charge_per_culture_day_nc
        full, cap = self._day_caps(c)
        entries[today].update(full_cap_nc=full, cap_nc=cap)
        if c["health"] is not None:
            entries[today]["health"] = c["health"]
        return {"culture": {k: c[k] for k in ("id", "label", "device_id", "health", "status", "simulated", "plated_at",
                                              "created_at", "description")},
                "resets_at": (today + 1) * 86400, "days": list(entries.values())}

    @staticmethod
    def _timeline_run(j: dict) -> dict:
        m = j["manifest"] or {}
        safety = m.get("safety") or {}
        p = j["params"] or {}
        return {"id": j["id"], "template": j["template"], "state": j["state"], "code": j["code"],
                "started_at": j["started_at"], "ended_at": j["ended_at"], "project": j["project"],
                "amplitude_ua": p.get("amplitude_ua"), "width_us": p.get("width_us"),
                # Until a run has a manifest the job holds the plan's charge, which is not what was admitted.
                "charge_nc": m.get("total_charge_nc"), "planned_nc": None if m else j["charge_nc"],
                "delivered_nc": safety.get("delivered_charge_nc"), "unconfirmed": safety.get("unconfirmed"),
                "denied": safety.get("denied"), "health": safety.get("health")}

    def overview(self) -> dict:
        now = time.time()
        day = now - 86400
        counts = {r["state"]: r["n"] for r in self.db.all("SELECT state, COUNT(*) AS n FROM jobs GROUP BY state")}
        rejected_today = self.db.all("SELECT code, COUNT(*) AS n FROM audit WHERE decision='deny' AND stage IN ('preflight','admit') "
                                     "AND ts>=? GROUP BY code", (day,))
        running = self.list(state="RUNNING", limit=5)
        wait = sum(self.queue_estimate(d["id"])["wait_s"] for d in self.inv.devices())
        cultures = []
        for c in self.inv.cultures():
            _, p = self._day_caps(c)
            used = self.store.charge_on(c["id"], now)
            cultures.append({**c, "budget": {"used_nc": round(used, 1), "cap_nc": p,
                                             "pct": round(100 * used / p, 1) if p else None}})
        last_reject = self.db.one("SELECT * FROM jobs WHERE state='REJECTED' AND created_at>=? ORDER BY created_at DESC LIMIT 1", (day,))
        return {"counts": counts, "running": running, "queue": {"length": counts.get("QUEUED", 0), "wait_s": round(wait, 1)},
                "rejected_today": {r["code"] or "?": r["n"] for r in rejected_today},
                "cultures": cultures, "devices": self.inv.devices(), "recent": self.list(limit=8),
                "last_rejected": self._view(last_reject) if last_reject else None}
