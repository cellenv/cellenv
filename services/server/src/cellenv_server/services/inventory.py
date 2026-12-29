"""Devices and cultures.

A device is either the built-in simulator (runs in this process) or a device agent that connects out
to this server. A culture lives on one device; jobs run on a culture. Health is 0..1 from
baselines: 0.4 active-channel ratio + 0.3 firing-rate stability + 0.3 stimulus responsiveness
(Part A initial weights, to be calibrated on real devices). Below 0.5 a culture is degraded and
taken out of scheduling.

A run records activity before and after it. If a template that stimulates leaves the culture much less
active, that template is held on that culture until an operator releases it. Other templates, and
recording without stimulation, still run, so the culture can be looked at.
"""
from __future__ import annotations

import math
import statistics
import time

from cellenv.terms import describe_culture
from cellenv.terms import label as term_label
from cellenv_protocol.limits import default_limits

from ..db import Database
from .audit import LabAudit
from .security import hash_token, new_id, new_token

CULTURE_STATUSES = ("active", "resting", "degraded", "retired")
DEGRADED_BELOW = 0.5
WEIGHTS = {"active_ratio": 0.4, "stability": 0.3, "responsiveness": 0.3}
SIM_DEVICE = "sim-01"
DECLARED_KEYS = {"layout", "backend", "model", "channel_count", "is_simulated", "calls", "electrodes",
                 "pitch_um", "round_trip_ms", "settle_ms", "measured", "notes"}
DECLARED_REQUIRED = {"layout", "channel_count", "calls"}
"""What a lab's declaration may and must name: `DeviceSpec.as_dict()` plus the array it is wired as.

A validation gates on the array, the channel count and the calls the adapter offers, so a declaration
that names none of them says nothing to check. Anything outside this set is a typo or a different
document, and reading past it is how a declaration nobody checked became a passing validation."""


def activity_drop(pre: dict | None, post: dict | None) -> float | None:
    """The share of the firing rate lost between two `firing_stats`, or None if they show no loss.

    A loss within three standard deviations of counting noise is no loss: with a baseline of a few spikes,
    a third of them go missing by chance."""
    if not pre or not post:
        return None
    (before, n_before), (after, n_after) = (
        (float(s["mean_rate_hz"]), float(s["duration_s"]) * len(s["per_channel_hz"])) for s in (pre, post))
    if not all(math.isfinite(x) and x >= 0 for x in (before, after)) or not (n_before > 0 and n_after > 0):
        raise ValueError("not a firing rate")
    lost = before - after
    return lost / before if lost > 3 * math.sqrt(before / n_before + after / n_after) else None


def describe_drop(pre_hz: float, post_hz: float) -> str:
    return f"activity fell {1 - post_hz / pre_hz:.0%} during a run ({pre_hz:.2f} to {post_hz:.2f} spikes/s per channel)"


class InventoryError(ValueError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def _declaration_faults(declared: dict) -> list[str]:
    """What a lab wrote that a validation could not measure a device against."""
    out = []
    layout = declared.get("layout")
    if not isinstance(layout, str) or not layout.strip():
        out.append("layout is the name of the array the device is wired as, such as mea-60")
    count = declared.get("channel_count")
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        out.append("channel_count is how many channels the array has, as a whole number of one or more")
    calls = declared.get("calls")
    if (not isinstance(calls, list) or not calls
            or not all(isinstance(c, str) and c.strip() for c in calls)):
        out.append("calls is the list of operations the adapter has to offer, such as [\"stim\", \"observe\"]")
    for key in ("round_trip_ms", "settle_ms", "pitch_um"):
        value = declared.get(key)
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0):
            out.append(f"{key} is a time or a distance greater than zero, or nothing at all")
    return out


def _description(given: dict | None) -> dict | None:
    try:
        return describe_culture(**(given or {}))
    except ValueError as e:
        raise InventoryError(422, str(e)) from None


class Inventory:
    def __init__(self, db: Database, audit: LabAudit, unreachable_after_s: float):
        self.db, self.audit = db, audit
        self.unreachable_after_s = unreachable_after_s
        self.connected: set[str] = set()          # device ids with an open agent connection

    # ---------- devices ----------
    def ensure_builtin_sim(self) -> None:
        if self.db.one("SELECT id FROM devices WHERE name=?", (SIM_DEVICE,)):
            return
        dev = {"id": "dev_sim01", "name": SIM_DEVICE, "kind": "sim", "driver": "inproc", "token_hash": None,
               "enabled": 1, "created_at": time.time(), "last_seen": None, "agent_version": None,
               "limits": default_limits("sim", SIM_DEVICE).to_dict(), "templates": None,
               "info": {"note": "Cellenv built-in simulator"}}
        self.db.insert("devices", dev)
        self.db.insert("cultures", {"id": "cul_sim01", "label": "SIM-01", "device_id": dev["id"], "plated_at": None,
                                    "health": 1.0, "status": "active", "simulated": 1, "rest_until": 0,
                                    "notes": "virtual culture on the simulator", "created_at": time.time()})

    def register_device(self, name: str, kind: str) -> tuple[dict, str]:
        if self.db.one("SELECT id FROM devices WHERE name=?", (name,)):
            raise InventoryError(409, f"device {name!r} already exists")
        token = new_token("mosd")
        dev = {"id": new_id("dev"), "name": name, "kind": kind, "driver": "agent", "token_hash": hash_token(token),
               "enabled": 1, "created_at": time.time(), "last_seen": None, "agent_version": None,
               "limits": None, "templates": None, "info": None, "declared": None}
        self.db.insert("devices", dev)
        self.audit.append("device", "record", f"device {name} ({kind}) registered")
        return self.device(dev["id"]), token

    def device_by_token(self, token: str) -> dict | None:
        return self.db.one("SELECT * FROM devices WHERE token_hash=? AND driver='agent'", (hash_token(token),))

    def device(self, device_id: str) -> dict | None:
        d = self.db.one("SELECT * FROM devices WHERE id=? OR name=?", (device_id, device_id))
        return self._view(d) if d else None

    def devices(self) -> list[dict]:
        return [self._view(d) for d in self.db.all("SELECT * FROM devices ORDER BY created_at")]

    def set_enabled(self, device_id: str, enabled: bool) -> dict:
        d = self.device(device_id)
        if d is None:
            raise InventoryError(404, "no such device")
        self.db.update("devices", "id", d["id"], enabled=1 if enabled else 0)
        return self.device(d["id"])

    def set_declared(self, device_id: str, declared: dict | None) -> dict:
        """What the lab says this device is, which a validation measures the device against.

        It is the lab's declaration and not the submitter's: a researcher who writes the spec a run is
        checked against has checked nothing, so a validation takes this and ignores whatever a submission
        carries. Declaring nothing is allowed and leaves item 1 unmeasured, which is what it is.
        """
        d = self.device(device_id)
        if d is None:
            raise InventoryError(404, "no such device")
        if declared is not None:
            unknown = sorted(set(declared) - DECLARED_KEYS)
            if unknown:
                raise InventoryError(400, f"{', '.join(unknown)} is not part of a device spec, so a "
                                          "declaration cannot name it; a declaration names "
                                          f"{', '.join(sorted(DECLARED_KEYS))}")
            missing = sorted(DECLARED_REQUIRED - set(declared))
            if missing:
                raise InventoryError(400, f"a declaration has to name {', '.join(missing)}: a validation "
                                          "cannot check what the lab did not say")
            # Checked here, where a person is typing it, and not at the next validation: a declaration that
            # cannot be compared with a device fails the check of a device that may be perfectly fine, and
            # `channel_count: "sixty"` failed it with a ValueError nobody could read.
            for why in _declaration_faults(declared):
                raise InventoryError(400, why)
        self.db.update("devices", "id", d["id"], declared=declared)
        self.audit.append("device", "record",
                          f"device {d['name']}: the lab "
                          + ("declared its spec" if declared else "withdrew its declared spec"))
        return self.device(d["id"])

    def hello(self, device_id: str, msg: dict) -> None:
        # What a finished run recorded about the array outlives a reconnection: an agent's handshake does
        # not carry it, and dropping it would send the health score back to its 64 channel guess.
        known = (self.device(device_id) or {}).get("info") or {}
        kept = {k: known[k] for k in ("device_channel_count",) if known.get(k)}
        # What the device says it is, as the agent read it from the device at handshake. A validation record
        # stands only against the same array, firmware and adapter, so this is what a submission compares it
        # with. An agent that could not read it, or one from before it was sent, leaves the last answer in
        # place: what nobody has read is not a change.
        said = msg.get("device") or {}
        # `electrodes` and `pitch_um` are kept the same way: an agent that cannot read the geometry leaves the
        # last answer standing, and a device nobody has ever read is drawn as a list of channel numbers.
        for field in ("layout", "firmware", "adapter_version", "model", "electrodes", "pitch_um", "calls"):
            value = said.get(field) if said.get(field) else known.get(field)
            if value:
                kept[field] = value
        self.db.update("devices", "id", device_id, last_seen=time.time(), agent_version=msg["agent_version"],
                       limits=msg["limits"], templates=msg["templates"],
                       info={**kept, "backend": msg["backend"], "device_kind": msg["device_kind"],
                             "channel_count": msg["channel_count"], "protocol": msg["protocol"],
                             # An agent from before this existed sends nothing here, and still connects.
                             "environment": msg.get("environment")})

    def environments(self) -> list[dict]:
        """What software each device is running, as its agent reported at handshake.

        A device that has never connected, or whose agent predates `cellenv-environment/1`, is listed with
        a null digest rather than left out: "we do not know what that one is running" is the answer an
        operator needs, and dropping the row would read as "there is no such device".
        """
        out = []
        for d in self.devices():
            info = d.get("info") or {}
            env = info.get("environment") or {}
            out.append({"id": d["id"], "name": d["name"], "status": d.get("status"),
                        "agent_version": d.get("agent_version"), "digest": env.get("digest"),
                        "python": env.get("python"), "cellenv": env.get("cellenv")})
        return out

    def seen(self, device_id: str) -> None:
        self.db.update("devices", "id", device_id, last_seen=time.time())

    def _view(self, d: dict) -> dict:
        d = {k: v for k, v in d.items() if k != "token_hash"}
        busy = self.db.one("SELECT id FROM jobs WHERE device_id=? AND state IN ('ASSIGNED','RUNNING') LIMIT 1", (d["id"],))
        if not d["enabled"]:
            status = "disabled"
        elif d["driver"] == "inproc" or (d["id"] in self.connected and d["last_seen"] and time.time() - d["last_seen"] < self.unreachable_after_s):
            status = "online"
        elif d["last_seen"] is None:
            status = "never_connected"
        else:
            status = "unreachable"
        d["status"] = status
        d["running_job"] = busy["id"] if busy else None
        return d

    # ---------- cultures ----------
    def add_culture(self, label: str, device_id: str, plated_at: float | None, notes: str | None,
                    description: dict | None = None) -> dict:
        dev = self.device(device_id)
        if dev is None:
            raise InventoryError(404, "no such device")
        if self.db.one("SELECT id FROM cultures WHERE label=?", (label,)):
            raise InventoryError(409, f"culture {label!r} already exists")
        info = _description(description)
        cid = new_id("cul")
        self.db.insert("cultures", {"id": cid, "label": label, "device_id": dev["id"], "plated_at": plated_at,
                                    "health": None, "status": "active", "simulated": 1 if dev["kind"] == "sim" else 0,
                                    "rest_until": 0, "notes": notes, "created_at": time.time(), "description": info})
        self.audit.append("health", "record", f"culture {label} added on {dev['name']}", culture_id=cid)
        return self.culture(cid)

    def culture(self, cid: str) -> dict | None:
        return self.db.one("SELECT * FROM cultures WHERE id=? OR label=?", (cid, cid))

    def cultures(self, device_id: str | None = None, include_retired: bool = False) -> list[dict]:
        where = [] if include_retired else ["status!='retired'"]
        args: tuple = ()
        if device_id:
            where.append("device_id=?")
            args = (device_id,)
        w = f"WHERE {' AND '.join(where)}" if where else ""
        return self.db.all(f"SELECT * FROM cultures {w} ORDER BY label", args)

    def set_status(self, cid: str, status: str, user: dict, note: str = "") -> dict:
        c = self.culture(cid)
        if c is None:
            raise InventoryError(404, "no such culture")
        if status not in CULTURE_STATUSES:
            raise InventoryError(422, f"status must be one of {CULTURE_STATUSES}")
        self.db.update("cultures", "id", c["id"], status=status)
        self.audit.append("health", "record", f"culture {c['label']} set to {status} by {user['name']}" + (f": {note}" if note else ""),
                          culture_id=c["id"])
        return self.culture(c["id"])

    def describe(self, cid: str, description: dict, user: dict) -> dict:
        """Replace what is recorded about a culture. Runs already assigned keep the description they had."""
        c = self.culture(cid)
        if c is None:
            raise InventoryError(404, "no such culture")
        info = _description(description)
        self.db.update("cultures", "id", c["id"], description=info)
        self.audit.append("health", "record", f"culture {c['label']} described by {user['name']}: "
                          + (", ".join(term_label(t) for t in info.values()) if info else "nothing"),
                          culture_id=c["id"], before=c["description"], after=info)
        return self.culture(c["id"])

    def record_device_channels(self, device_id: str, count: int) -> None:
        """What a finished run says the device's array held, which its handshake cannot: an agent reports
        the channel count of its safety policy, and that is a ceiling on stimulation, not the array."""
        d = self.device(device_id)
        if d is None or count < 1:
            return
        info = dict(d.get("info") or {})
        if info.get("device_channel_count") == count:
            return
        info["device_channel_count"] = count
        self.db.update("devices", "id", d["id"], info=info)

    def health_history(self, cid: str, limit: int = 30) -> list[dict]:
        return self.db.all("SELECT * FROM health_samples WHERE culture_id=? ORDER BY ts DESC LIMIT ?", (cid, limit))[::-1]

    def record_health(self, cid: str, job_id: str, channel_count: int, baseline: dict | None,
                      responsiveness: float | None) -> dict | None:
        """Update a culture's health from a finished job. Returns the sample, or None without data."""
        c = self.culture(cid)
        if c is None or baseline is None:
            return None
        # Never above 1: a ratio over 1 means the channel count is wrong, and a wrong count must not
        # earn a culture a bonus on the part of the score that asks how much of the array is alive.
        active_ratio = min(1.0, baseline["active_channels"] / max(channel_count, 1))
        rate = baseline["mean_rate_hz"]
        week = [s["mean_rate_hz"] for s in self.db.all(
            "SELECT mean_rate_hz FROM health_samples WHERE culture_id=? AND ts>=? AND mean_rate_hz IS NOT NULL",
            (c["id"], time.time() - 7 * 86400))]
        median = statistics.median(week) if week else None
        stability = 1.0 if not median else max(0.0, 1.0 - abs(rate - median) / median)
        if responsiveness is None:
            last = self.db.one("SELECT responsiveness FROM health_samples WHERE culture_id=? AND responsiveness IS NOT NULL "
                               "ORDER BY ts DESC LIMIT 1", (c["id"],))
            responsiveness = last["responsiveness"] if last else None
        parts = {"active_ratio": active_ratio, "stability": stability, "responsiveness": responsiveness}
        present = {k: v for k, v in parts.items() if v is not None}
        health = sum(WEIGHTS[k] * v for k, v in present.items()) / sum(WEIGHTS[k] for k in present)
        health = round(max(0.0, min(1.0, health)), 3)
        sample = {"culture_id": c["id"], "ts": time.time(), "health": health, "active_ratio": round(active_ratio, 3),
                  "mean_rate_hz": rate, "responsiveness": responsiveness, "job_id": job_id}
        self.db.insert("health_samples", sample)
        status = c["status"]
        if health < DEGRADED_BELOW and status == "active":
            status = "degraded"
            self.audit.append("health", "deny", f"culture {c['label']} health {health:.2f} < {DEGRADED_BELOW}: "
                              "taken out of scheduling, operator review needed", culture_id=c["id"], job_id=job_id, code="HEALTH")
        self.db.update("cultures", "id", c["id"], health=health, status=status)
        return sample

    # ---------- holds ----------
    def holds(self, cid: str, template: str | None = None) -> list[dict]:
        """The templates held on a culture now, oldest first."""
        rows = self.db.all("SELECT job_id, template, pre_hz, post_hz, created_at FROM template_holds "
                           "WHERE culture_id=? AND released_at IS NULL ORDER BY created_at", (cid,))
        return [r for r in rows if template is None or r["template"] == template]

    def hold(self, cid: str, template: str, job_id: str, pre_hz: float, post_hz: float) -> None:
        """Hold a template on a culture. A run holds once, however often its result is taken in."""
        if self.db.one("SELECT job_id FROM template_holds WHERE job_id=?", (job_id,)):
            return
        self.audit.append("health", "deny", f"template {template} held: {describe_drop(pre_hz, post_hz)}, "
                          "operator release needed", culture_id=cid, job_id=job_id, code="TEMPLATE_HELD",
                          template=template, pre_hz=pre_hz, post_hz=post_hz)
        self.db.insert("template_holds", {"job_id": job_id, "culture_id": cid, "template": template, "pre_hz": pre_hz,
                                          "post_hz": post_hz, "created_at": time.time()})

    def release(self, cid: str, template: str, user: dict, note: str) -> dict:
        """Let a held template run on a culture again. The note says why, and is kept in the audit log."""
        c = self.culture(cid)
        if c is None:
            raise InventoryError(404, "no such culture")
        held = self.holds(c["id"], template)
        if not held:
            raise InventoryError(409, f"template {template} is not held on culture {c['label']}")
        self.audit.append("health", "record", f"template {template} released on culture {c['label']} by {user['name']}: {note}",
                          culture_id=c["id"], template=template, held_by=[h["job_id"] for h in held])
        for h in held:
            self.db.update("template_holds", "job_id", h["job_id"], released_at=time.time(), released_by=user["id"], note=note)
        return {**self.culture(c["id"]), "holds": self.holds(c["id"])}
