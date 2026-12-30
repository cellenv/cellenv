"""Preregistration and control arms (Part B, the research track).

A study is registered before any run: the question, the hypothesis, the template at a version, the
parameters the protocol fixes, and the arms with how many runs each is planned for. Registration
fixes a digest over all of that, and nothing in a study changes afterwards -- a different protocol
is a different study. A run submitted under a study is given its arm by the server, balanced over
what each arm has been assigned so far, so whoever submits does not choose which arm a culture goes
into. The job keeps its study and arm, and the audit log records the registration, every assignment
and the close, so the record of what was planned predates the runs that answer it.

Arms differ only in the parameters they override. One arm with no overrides is the control arm of a
study whose other arms change something; `control` names which arm that is, for the analysis.

A study may also record the ethics approval it runs under: the board, the approval (IRB) number, the day
it was given and the day it runs out. It is part of the digest, so the number cannot be added afterwards
or quietly changed, and the server stops giving arms to new runs once the approval has run out -- the
runs already finished keep theirs. `CELLENV_REQUIRE_APPROVAL=1` makes the record a condition of
registering at all, for a lab whose rules say no study is preregistered without one.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import random
import shutil
import tempfile
import time
from pathlib import Path

from cellenv.lake import LakeError, export_lake
from cellenv.mixed import AnalysisError, analyze_lake

from ..core.logging import log
from ..db import Database
from .audit import LabAudit
from .security import new_id
from .users import can

logger = logging.getLogger("cellenv.studies")
SPEC = "cellenv-study/1"
OPEN, CLOSED = "open", "closed"
# A run that was refused never reached a culture, so it leaves the arm it was given open for the next run.
COUNTED = "state != 'REJECTED'"


def _holes(film: object) -> list[tuple]:
    """A film as the thing two studies can be the same about: every hole, in the film's own order."""
    holes = (film or {}).get("holes") if isinstance(film, dict) else None
    if not isinstance(holes, list):
        return []
    out = []
    for h in holes:
        if not isinstance(h, dict):
            continue
        # A film is read before it is registered, so a position here is a number. A study registered
        # before that reading existed may hold anything, and comparing two studies is no place to raise:
        # a position that is not a number is kept as itself, which equals only the same thing again.
        pos = []
        for key in ("x_um", "y_um"):
            try:
                pos.append(round(float(h.get(key) or 0.0), 3))
            except (TypeError, ValueError):
                pos.append(repr(h.get(key)))
        out.append((str(h.get("id")), str(h.get("param")), str(h.get("role")), *pos))
    return out


def _moved(offset: object) -> bool:
    """A hole moved by nothing has not been moved, whichever way the offset is written."""
    if isinstance(offset, dict):
        return any(_moved(v) for v in offset.values())
    if isinstance(offset, (list, tuple)):
        return any(_moved(v) for v in offset)
    try:
        return round(float(offset), 6) != 0.0
    except (TypeError, ValueError):
        return True


class StudyError(ValueError):
    def __init__(self, status: int, message: str, code: str | None = None):
        super().__init__(message)
        self.status, self.code = status, code


def protocol_digest(body: dict) -> str:
    """Over everything a study fixes, so a deviation can be told from the plan it departs from."""
    fixed = {"spec": SPEC, "template": body["template"], "template_version": body["template_version"],
             "params": body["params"], "arms": body["arms"], "control": body.get("control")}
    if body.get("film"):
        # Only in the digest when there is one, so every study registered before films existed keeps the
        # digest it was registered with.
        fixed["film"] = body["film"]
    if body.get("approval"):
        # Only in the digest when there is one, so every study registered before approvals existed keeps
        # the digest it was registered with.
        fixed["approval"] = body["approval"]
    return hashlib.sha256(json.dumps(fixed, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def approval_state(approval: dict | None, now: float | None = None) -> dict | None:
    """Where an approval stands today: how many days are left, and whether it has run out.

    `days_left` counts whole days from today to the last day the approval covers, so 0 means it covers
    today and nothing after. An approval with no end date never runs out and has no count.

    Today is the server's own date, not UTC: a board writes its dates in the lab's calendar, and a lab
    nine hours ahead of UTC would otherwise read one day too many all morning and keep taking runs under
    an approval that ran out the night before."""
    if not approval:
        return None
    today = dt.date.fromtimestamp(now if now is not None else time.time())
    out = {**approval, "expired": False, "days_left": None}
    if approval.get("expires_on"):
        last = dt.date.fromisoformat(approval["expires_on"])
        out["days_left"] = (last - today).days
        out["expired"] = out["days_left"] < 0
    return out


class Studies:
    def __init__(self, db: Database, audit: LabAudit, rng: random.Random | None = None,
                 require_approval: bool = False):
        self.db, self.audit = db, audit
        self.require_approval = require_approval
        # Allocation among the arms that are furthest behind is drawn, not taken in turn, so the next
        # arm cannot be worked out in advance. Tests pass a seeded Random.
        self.rng = rng or random.SystemRandom()

    # ---------- registering ----------
    def register(self, user: dict, body: dict, template_version: str) -> dict:
        if not can(user, "submit"):
            raise StudyError(403, "your role cannot register a study")
        arms = [{"name": a["name"], "params": a.get("params") or {}, "planned_n": a["planned_n"]} for a in body["arms"]]
        names = [a["name"] for a in arms]
        if len(set(names)) != len(names):
            raise StudyError(400, "each arm needs its own name")
        approval = body.get("approval")
        if approval is None and self.require_approval:
            raise StudyError(400, "this lab registers no study without its ethics approval: give the board, the "
                             "approval number and the dates", "APPROVAL_REQUIRED")
        if approval:
            given, last = dt.date.fromisoformat(approval["approved_on"]), approval.get("expires_on")
            if last is not None:
                last = dt.date.fromisoformat(last)
                if last < given:
                    raise StudyError(400, f"the approval runs out on {last} but was given on {given}")
            state = approval_state(approval)
            if state["expired"]:
                raise StudyError(400, f"approval {approval['protocol_id']} ran out on {approval['expires_on']}: "
                                 "a study cannot be registered under an approval that has run out",
                                 "APPROVAL_EXPIRED")
        control = body.get("control")
        if control is not None and control not in names:
            raise StudyError(400, f"the control arm {control!r} is not one of the arms ({', '.join(names)})")
        fixed = {"template": body["template"], "template_version": template_version,
                 "params": body.get("params") or {}, "arms": arms, "control": control}
        if body.get("film"):
            fixed["film"] = body["film"]
        if approval:
            fixed["approval"] = approval
        for arm in arms:
            clash = sorted(set(arm["params"]) & set(fixed["params"]))
            if clash:
                raise StudyError(400, f"arm {arm['name']!r} overrides {', '.join(clash)}, which the protocol fixes")
        row = {"id": new_id("study"), "title": body["title"], "question": body["question"],
               "hypothesis": body["hypothesis"], "approval": approval, "film": body.get("film"), **fixed,
               "digest": protocol_digest(fixed),
               "status": OPEN, "notes": body.get("notes"), "registered_by": user["id"],
               "registered_at": time.time(), "closed_at": None, "closed_by": None, "close_note": None}
        self.db.insert("studies", row)
        planned = sum(a["planned_n"] for a in arms)
        self.audit.append("study", "record",
                          f"{row['title']} preregistered: {row['template']}@{template_version}, "
                          f"{len(arms)} arms, {planned} runs planned"
                          + (f", under approval {approval['protocol_id']} ({approval['authority']})"
                             if approval else ""),
                          study=row["id"], digest=row["digest"], arms=names, control=control,
                          approval=approval["protocol_id"] if approval else None)
        log(logger, logging.INFO, "study registered", study=row["id"], arms=len(arms), planned=planned)
        return self.view(row["id"])

    def close(self, user: dict, sid: str, note: str) -> dict:
        study = self._row(sid)
        if study["status"] == CLOSED:
            raise StudyError(409, "this study is already closed")
        if study["registered_by"] != user["id"] and user["role"] != "admin":
            raise StudyError(403, "only the person who registered this study or an admin can close it")
        self.db.update("studies", "id", sid, status=CLOSED, closed_at=time.time(), closed_by=user["id"], close_note=note)
        p = self.progress(sid)
        self.audit.append("study", "record", f"{study['title']} closed: {note}", study=sid,
                          digest=study["digest"], assigned=p["assigned"], completed=p["completed"])
        return self.view(sid)

    # ---------- reads ----------
    def _row(self, sid: str) -> dict:
        row = self.db.one("SELECT * FROM studies WHERE id=?", (sid,))
        if row is None:
            raise StudyError(404, "no such study")
        return row

    def get(self, sid: str) -> dict | None:
        return self.db.one("SELECT * FROM studies WHERE id=?", (sid,))

    def progress(self, sid: str) -> dict:
        """Per arm: how many runs it has been given, and how many of those finished."""
        study = self._row(sid)
        counts = {a["name"]: {"assigned": 0, "completed": 0} for a in study["arms"]}
        for r in self.db.all(f"SELECT arm, state, COUNT(*) AS n FROM jobs WHERE study_id=? AND {COUNTED} GROUP BY arm, state",
                             (sid,)):
            c = counts.get(r["arm"])
            if c is None:
                continue
            c["assigned"] += r["n"]
            if r["state"] == "COMPLETED":
                c["completed"] += r["n"]
        arms = [{**a, **counts[a["name"]], "remaining": max(0, a["planned_n"] - counts[a["name"]]["completed"]),
                 "is_control": a["name"] == study["control"]} for a in study["arms"]]
        return {"arms": arms, "planned": sum(a["planned_n"] for a in arms),
                "assigned": sum(a["assigned"] for a in arms), "completed": sum(a["completed"] for a in arms),
                "complete": all(a["completed"] >= a["planned_n"] for a in arms)}

    def view(self, sid: str) -> dict:
        study = self._row(sid)
        names = {u["id"]: u["name"] for u in self.db.all("SELECT id, name FROM users")}
        names.update({"local": "local admin", "admin": "admin token"})
        return {**study, **self.progress(sid), "approval": approval_state(study.get("approval")),
                "registered_by_name": names.get(study["registered_by"], study["registered_by"]),
                "closed_by_name": names.get(study["closed_by"], study["closed_by"]) if study["closed_by"] else None}

    def list(self, status: str | None = None) -> list[dict]:
        sql = "SELECT id FROM studies" + (" WHERE status=?" if status else "") + " ORDER BY registered_at DESC"
        return [self.view(r["id"]) for r in self.db.all(sql, (status,) if status else ())]

    def runs(self, sid: str, limit: int = 100) -> list[dict]:
        self._row(sid)
        return self.db.all("SELECT id, arm, state, code, culture_id, created_at, ended_at FROM jobs "
                           "WHERE study_id=? ORDER BY created_at DESC LIMIT ?", (sid, limit))

    # ---------- submitting under a study ----------
    def arm(self, study: dict, name: str) -> dict:
        for a in study["arms"]:
            if a["name"] == name:
                return a
        raise StudyError(400, f"study {study['id']} has no arm {name!r}")

    def allocate(self, study: dict) -> dict:
        """The arm that is furthest from its planned number of runs; a draw among those that tie."""
        if study["status"] != OPEN:
            raise StudyError(409, f"study {study['id']} is closed to new runs", "STUDY_CLOSED")
        # The approval covers the runs it covers. One that has run out stops new runs here, where the
        # server hands out an arm, rather than at the device: a run already given an arm keeps it.
        state = approval_state(study.get("approval"))
        if state and state["expired"]:
            raise StudyError(409, f"approval {state['protocol_id']} for {study['title']} ran out on "
                             f"{state['expires_on']}: renew it and register the study that follows it",
                             "APPROVAL_EXPIRED")
        p = self.progress(study["id"])
        open_arms = [a for a in p["arms"] if a["assigned"] < a["planned_n"]]
        if not open_arms:
            raise StudyError(409, f"every arm of {study['title']} has the runs it planned for", "STUDY_COMPLETE")
        fewest = min(a["assigned"] for a in open_arms)
        return self.rng.choice([a for a in open_arms if a["assigned"] == fewest])

    def plan(self, study: dict, arm_name: str | None, req: dict) -> dict:
        """What a run under this study must be: the registered template and parameters, with the arm's
        own overrides on top. A request that asks for anything else is a deviation and is refused."""
        if req.get("template") and req["template"] != study["template"]:
            raise StudyError(409, f"{study['title']} is registered for {study['template']}, not {req['template']}",
                             "STUDY_MISMATCH")
        asked = req.get("params") or {}
        arm = self.arm(study, arm_name) if arm_name else self.allocate(study)
        params = {**study["params"], **arm["params"]}
        differs = sorted(k for k in asked if asked[k] != params.get(k))
        if differs:
            raise StudyError(409, f"{', '.join(differs)} would depart from what {study['title']} registered. "
                             "Submit without them, or register another study", "STUDY_MISMATCH")
        film = self._film_for(study, req)
        return {"study": study, "arm": arm["name"], "params": params, "film": film,
                "template": study["template"], "template_version": study["template_version"]}

    @staticmethod
    def _film_for(study: dict, req: dict) -> dict | None:
        """The film this run must use, and a refusal when the submission asks for another one.

        A study that registered a film registered the holes -- what each one is for and where it sits --
        and not the channel numbers, which is the point: the same plan runs on a device whose array is
        numbered differently. So moving or turning the whole film is not a deviation even though the
        numbers come out different; the geometry of the experiment is unchanged. Moving one hole on its
        own is a deviation, because it changes what the experiment stimulates relative to everything else.
        """
        mine = study.get("film")
        if not mine:
            # A study registered with channel numbers compares the numbers, as it always did. A film
            # submitted under one would decide those numbers by where it landed, which is not what was
            # registered.
            if req.get("film"):
                raise StudyError(409, f"{study['title']} registered channel numbers, not a film. Submit the "
                                 "channels it registered, or register another study", "STUDY_MISMATCH")
            return None
        if req.get("film") is not None and _holes(req["film"]) != _holes(mine):
            raise StudyError(409, f"this film is not the one {study['title']} registered. Submit its film, or "
                             "register another study", "STUDY_MISMATCH")
        placement = req.get("placement")
        # An empty object is not a placement: it says no more about where the film sits than nothing does.
        if not isinstance(placement, dict) or placement.get("x_um") is None or placement.get("y_um") is None:
            # Where the film sits decides which electrodes the run stimulates. Without it the film would
            # be laid at the array's own origin, which is a corner, and the run would stimulate whatever
            # happens to be there -- a place nobody chose. A study that registered a film asks for one.
            raise StudyError(422, f"{study['title']} registered a film, so a run under it says where the "
                             "film sits. Lay the film on the array and submit the placement it gives",
                             "PLACEMENT_REQUIRED")
        # A hole recorded as moved by nothing is where the film puts it, so it is not a deviation. What the
        # moved holes are keyed by is read here rather than trusted: this runs before the placement itself
        # is read, so a list where a map belongs would otherwise be an error with no answer in it.
        raw_moved = placement.get("moved") or {}
        if not isinstance(raw_moved, dict):
            raise StudyError(422, "the moved holes of a placement are an object keyed by hole id",
                             "PLACEMENT_INVALID")
        moved = sorted(k for k, v in raw_moved.items() if _moved(v))
        if moved:
            raise StudyError(409, f"{', '.join(moved)} would be moved away from the rest of the film, which "
                             f"departs from what {study['title']} registered. Move or turn the whole film "
                             "instead, or register another study", "STUDY_MISMATCH")
        return mine

    # ---------- the runs of a study as tables ----------
    def export_lake(self, sid: str, dest, fmt: str = "parquet") -> dict:
        """The finished runs of this study as `runs`, `trials` and `channels` under folder `dest`, with the
        study's registration beside them, so an analysis of the study starts from one folder."""
        study = self._row(sid)
        runs = [r for r in self.db.all(
            "SELECT id, arm, culture_id, output_dir, provenance FROM jobs WHERE study_id=? AND output_dir IS NOT NULL "
            "AND manifest IS NOT NULL ORDER BY created_at", (sid,)) if r["output_dir"]]
        if not runs:
            raise StudyError(409, f"{study['title']} has no finished run to export yet", "STUDY_EMPTY")
        # What the lab knows and a result package does not: which study and arm the run was, and the culture
        # it ran on by the lab's own id.
        approval = study.get("approval") or {}
        extra = {r["id"]: {"study_id": sid, "arm": r["arm"], "study_digest": study["digest"],
                           "approval_authority": approval.get("authority"),
                           "approval_protocol_id": approval.get("protocol_id"),
                           "culture_id": r["culture_id"],
                           "div_days": ((r["provenance"] or {}).get("culture") or {}).get("div_days"),
                           "server_version": (r["provenance"] or {}).get("server_version")} for r in runs}
        try:
            record = export_lake([r["output_dir"] for r in runs], dest, fmt=fmt, extra=extra)
        except LakeError as e:
            raise StudyError(422, str(e), "LAKE_UNAVAILABLE") from None
        Path(dest, "study.json").write_text(json.dumps(self.view(sid), indent=1, ensure_ascii=False) + "\n")
        self.audit.append("study", "record", f"{study['title']}: {record['runs']} runs exported as {fmt} tables",
                          study=sid, digest=study["digest"], runs=record["runs"])
        return record

    def analysis(self, sid: str, response: str = "mean_evoked_spikes_per_trial",
                 covariates: tuple[str, ...] = ()) -> dict:
        """The arms of this study compared over its finished runs, with the culture as a random effect.

        The reason it is here and not left to a notebook: the lab server is the only place that knows which
        culture each run was on, and a comparison that forgets that several runs share a culture reports a
        difference as better determined than the runs can show."""
        study = self._row(sid)
        work = Path(tempfile.mkdtemp(prefix="cellenv-analysis-"))
        try:
            record = self.export_lake(sid, work, fmt="csv")
            fit = analyze_lake(work, response=response, covariates=covariates,
                               reference=study.get("control") or None)
        except AnalysisError as e:
            raise StudyError(422, str(e), "ANALYSIS_UNAVAILABLE") from None
        finally:
            shutil.rmtree(work, ignore_errors=True)
        out = fit.as_dict()
        out["study"] = {"id": sid, "title": study["title"], "digest": study["digest"], "runs": record["runs"]}
        return out

    def refused(self, study: dict, message: str, code: str | None) -> None:
        self.audit.append("study", "deny", f"{study['title']}: {message}"[:300], study=study["id"],
                          digest=study["digest"], code=code)

    def assigned(self, study: dict, arm: str, job_id: str, culture_id: str | None) -> None:
        self.audit.append("study", "record", f"{study['title']}: this run is arm {arm}", job_id=job_id,
                          culture_id=culture_id, study=study["id"], digest=study["digest"], arm=arm)
