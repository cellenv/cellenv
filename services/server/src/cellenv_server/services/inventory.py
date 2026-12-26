"""Devices and cultures.

A device is either the built-in simulator (runs in this process) or a device agent that connects out
to this server. A culture lives on one device; jobs run on a culture. Health is 0..1 from
baselines: 0.4 active-channel ratio + 0.3 firing-rate stability + 0.3 stimulus responsiveness
(Part A initial weights, to be calibrated on real devices). Below 0.5 a culture is degraded and
taken out of scheduling.
"""
from __future__ import annotations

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


class InventoryError(ValueError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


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
               "limits": None, "templates": None, "info": None}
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

    def hello(self, device_id: str, msg: dict) -> None:
        self.db.update("devices", "id", device_id, last_seen=time.time(), agent_version=msg["agent_version"],
                       limits=msg["limits"], templates=msg["templates"],
                       info={"backend": msg["backend"], "device_kind": msg["device_kind"],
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

    def health_history(self, cid: str, limit: int = 30) -> list[dict]:
        return self.db.all("SELECT * FROM health_samples WHERE culture_id=? ORDER BY ts DESC LIMIT ?", (cid, limit))[::-1]

    def record_health(self, cid: str, job_id: str, channel_count: int, baseline: dict | None,
                      responsiveness: float | None) -> dict | None:
        """Update a culture's health from a finished job. Returns the sample, or None without data."""
        c = self.culture(cid)
        if c is None or baseline is None:
            return None
        active_ratio = baseline["active_channels"] / max(channel_count, 1)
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
