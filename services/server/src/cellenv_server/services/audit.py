"""The lab audit chain: one append-only, hash-chained record of every decision the lab server makes
(preflight, assign, admit, result, health, policy, cancel, study). It uses the same chaining rules as
cellenv-envelope's AuditLog, so `verify_chain` checks it. Each job's per-pulse chain (audit.jsonl in its
result folder) is anchored here by its head hash in the `result` entry.

The chain itself is anchored outside the database by `witness.py`, when the lab names a file for it."""
from __future__ import annotations

import hashlib
import json
import logging
import time

from cellenv_envelope import key_id, unknown_key, verify_chain
from cellenv_envelope.audit import GENESIS, is_signed, sign

from ..core.logging import log
from ..db import Database
from .witness import Witness

logger = logging.getLogger("cellenv.audit")
STAGES = ("preflight", "submit", "assign", "admit", "progress", "result", "cancel", "health", "policy", "device", "audit", "study")


class AuditKeyError(RuntimeError):
    """The lab's chain is signed and this process has no key to go on signing it with."""


def _canon(d: dict) -> bytes:
    return json.dumps(d, sort_keys=True, separators=(",", ":")).encode()


class LabAudit:
    """`keys` are all the keys a signature may be checked with; `key`, the current one, signs."""

    def __init__(self, db: Database, key: bytes | None, keys: list[bytes] | None = None, witness: Witness | None = None):
        self.db, self.key, self.witness = db, key, witness
        self.keys = keys if keys is not None else ([key] if key else [])

    def begin(self) -> None:
        """Before the first entry of this process: note a change of key or a new witness in the chain itself."""
        last = self._last()
        if last and is_signed(last) and not self.key:
            raise AuditKeyError("this lab's audit log is signed. Set CELLENV_AUDIT_KEY: an unsigned entry after a signed "
                                "one cannot be told from a forged one. If the key is lost, set a new one")
        created = False
        if self.witness:                             # before anything is appended, so its first line has a file to go to
            try:
                created = self.witness.create()
            except OSError as e:
                log(logger, logging.ERROR, "the audit witness cannot be started", path=str(self.witness.path), error=str(e))
        if last and self.key and not self._signed_by_current(last):
            was = last.get("key_id") or ("a key from before keys had names" if is_signed(last) else None)
            if is_signed(last) and not self._known(last):
                log(logger, logging.WARNING, "earlier audit entries were signed with a key this server does not have; "
                    "add it to CELLENV_AUDIT_VERIFY_KEYS", key=was)
            self.append("audit", "record", f"signing key changed from {was} to {key_id(self.key)}" if was
                        else f"signing starts here, with key {key_id(self.key)}", code="KEY_CHANGED" if was else "SIGNING_STARTED")
        if self.witness:
            if created:
                earlier = self.db.one("SELECT seq FROM audit WHERE code='WITNESS_STARTED' ORDER BY seq DESC LIMIT 1")
                if earlier:
                    log(logger, logging.WARNING, "a new audit witness was started, though this lab had one: if its disk "
                        "is not mounted, stop the server and mount it", path=str(self.witness.path), earlier_seq=earlier["seq"])
                self.append("audit", "record", f"witness file started: {self.witness.path}", code="WITNESS_STARTED")
            elif last := self._last():
                self.witness.note(last["seq"], last["hash"])
        if not (v := self.verify())["ok"]:
            log(logger, logging.ERROR, "the lab audit chain does not verify", broken_at=v["broken_at"], unknown_key=v["unknown_key"],
                witness_differs_at=(v["witness"] or {}).get("differs_at"))

    def close(self) -> None:
        if self.witness:
            self.witness.close()

    def _last(self) -> dict | None:
        return self.db.one("SELECT * FROM audit ORDER BY seq DESC LIMIT 1")

    def _known(self, entry: dict) -> bool:
        return any(sign(k, entry["hash"]) == entry.get("sig") for k in self.keys)

    def _signed_by_current(self, entry: dict) -> bool:
        return entry.get("sig") == sign(self.key, entry["hash"])

    def append(self, stage: str, decision: str, message: str, *, job_id: str | None = None,
               culture_id: str | None = None, code: str | None = None, **data) -> dict:
        assert stage in STAGES and decision in ("pass", "deny", "record")
        with self.db.lock:
            last = self._last()
            seq = 0 if last is None else last["seq"] + 1
            prev = GENESIS if last is None else last["hash"]
            body = {"seq": seq, "prev": prev, "ts": round(time.time(), 3), "stage": stage, "job_id": job_id,
                    "culture_id": culture_id, "decision": decision, "code": code, "message": message, "data": data}
            if self.key:
                body["key_id"] = key_id(self.key)
            h = hashlib.sha256(_canon(body)).hexdigest()
            entry = {**body, "hash": h, "sig": sign(self.key, h) if self.key else None}
            self.db.insert("audit", entry)
        if self.witness:
            self.witness.note(seq, h)
        return entry

    def entries(self) -> list[dict]:
        rows = self.db.all("SELECT * FROM audit ORDER BY seq")
        return [{k: v for k, v in r.items() if not (k in ("sig", "key_id") and v is None)} for r in rows]

    def verify(self) -> dict:
        noted = self._read_witness()                     # before the entries, so none of its lines can be newer
        rows = self.entries()
        signed_from = next((e["seq"] for e in rows if is_signed(e)), None)
        bad = verify_chain(rows, self.keys, signed_from=signed_from or 0) if signed_from is not None else verify_chain(rows)
        missing = unknown_key(rows[bad], self.keys) if self.keys and bad is not None and bad < len(rows) else None
        if bad is None and self.key and rows and not self._signed_by_current(rows[-1]):
            bad = len(rows) - 1                          # `begin` signs with the current key before anything else is added
        witness = self._compare(noted, rows) if self.witness else None
        if bad is None and witness:
            bad = witness["differs_at"]
        return {"ok": bad is None, "broken_at": bad, "entries": len(rows),
                "head": rows[-1]["hash"] if rows else GENESIS, "signed": self.key is not None,
                "signed_from": signed_from, "unknown_key": missing, "witness": witness, "checked_at": time.time()}

    def _read_witness(self) -> list[dict] | str:
        if self.witness is None:
            return []
        try:
            return self.witness.read()
        except OSError as e:
            return str(e)

    def _compare(self, noted: list[dict] | str, rows: list[dict]) -> dict:
        """`differs_at` is the first entry that is gone or is not the one the witness was told of."""
        if isinstance(noted, str):
            return {"ok": False, "error": noted, "differs_at": None, "lines": 0, "first_seq": None, "last_seq": None}
        differs = None
        for w in noted:
            if not (0 <= w["seq"] < len(rows)) or rows[w["seq"]]["hash"] != w["head"]:
                at = min(max(w["seq"], 0), len(rows))
                differs = at if differs is None else min(differs, at)
        return {"ok": differs is None and self.witness.error is None, "error": self.witness.error, "differs_at": differs,
                "lines": len(noted), "first_seq": noted[0]["seq"] if noted else None,
                "last_seq": noted[-1]["seq"] if noted else None}

    def run_head(self, job_id: str) -> str | None:
        """Where a run's own chain ended when its result was accepted, as this chain recorded it."""
        for r in self.db.all("SELECT data FROM audit WHERE job_id=? AND stage='result' ORDER BY seq DESC", (job_id,)):
            if r["data"].get("audit_head"):
                return r["data"]["audit_head"]
        return None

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
