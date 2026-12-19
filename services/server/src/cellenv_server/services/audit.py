"""The lab audit chain: one append-only, hash-chained record of every decision the lab server makes
(preflight, assign, admit, result, health, policy, cancel). It uses the same chaining rules as
cellenv-envelope's AuditLog, so `verify_chain` checks it. Each job's per-pulse chain (audit.jsonl in its
result folder) is anchored here by its head hash in the `result` entry."""
from __future__ import annotations

import hashlib
import hmac
import json
import time

from cellenv_envelope import verify_chain
from cellenv_envelope.audit import GENESIS

from ..db import Database

STAGES = ("preflight", "submit", "assign", "admit", "progress", "result", "cancel", "health", "policy", "device")


def _canon(d: dict) -> bytes:
    return json.dumps(d, sort_keys=True, separators=(",", ":")).encode()


class LabAudit:
    def __init__(self, db: Database, key: bytes | None):
        self.db, self.key = db, key

    def append(self, stage: str, decision: str, message: str, *, job_id: str | None = None,
               culture_id: str | None = None, code: str | None = None, **data) -> dict:
        assert stage in STAGES and decision in ("pass", "deny", "record")
        with self.db.lock:
            last = self.db.one("SELECT seq, hash FROM audit ORDER BY seq DESC LIMIT 1")
            seq = 0 if last is None else last["seq"] + 1
            prev = GENESIS if last is None else last["hash"]
            body = {"seq": seq, "prev": prev, "ts": round(time.time(), 3), "stage": stage, "job_id": job_id,
                    "culture_id": culture_id, "decision": decision, "code": code, "message": message, "data": data}
            h = hashlib.sha256(_canon(body)).hexdigest()
            sig = hmac.new(self.key, h.encode(), hashlib.sha256).hexdigest() if self.key else None
            self.db.insert("audit", {**body, "hash": h, "sig": sig})
        return {**body, "hash": h, "sig": sig}

    def entries(self) -> list[dict]:
        rows = self.db.all("SELECT * FROM audit ORDER BY seq")
        return [{k: v for k, v in r.items() if not (k == "sig" and v is None)} for r in rows]

    def verify(self) -> dict:
        rows = self.entries()
        bad = verify_chain(rows, self.key)
        return {"ok": bad is None, "broken_at": bad, "entries": len(rows),
                "head": rows[-1]["hash"] if rows else GENESIS, "signed": self.key is not None,
                "checked_at": time.time()}

    def query(self, *, q: str | None = None, decision: str | None = None, code: str | None = None,
              stage: str | None = None, since: float | None = None, job_id: str | None = None,
              limit: int = 50, offset: int = 0) -> tuple[int, list[dict]]:
        where, args = [], []
        if q:
            where.append("(job_id LIKE ? OR culture_id LIKE ? OR message LIKE ?)")
            args += [f"%{q}%"] * 3
        for col, val in (("decision", decision), ("code", code), ("stage", stage), ("job_id", job_id)):
            if val:
                where.append(f"{col}=?")
                args.append(val)
        if since:
            where.append("ts>=?")
            args.append(since)
        w = f"WHERE {' AND '.join(where)}" if where else ""
        total = self.db.execute(f"SELECT COUNT(*) FROM audit {w}", tuple(args)).fetchone()[0]
        rows = self.db.all(f"SELECT * FROM audit {w} ORDER BY seq DESC LIMIT ? OFFSET ?", tuple(args) + (limit, offset))
        return total, rows
