"""Append-only audit log. Each entry carries the hash of the previous one, so any edit, deletion or
reordering breaks the chain. With a key, each entry is also HMAC-signed by the device agent."""
from __future__ import annotations

import hashlib
import hmac
import json

GENESIS = "0" * 64


def _canon(d: dict) -> bytes:
    return json.dumps(d, sort_keys=True, separators=(",", ":")).encode()


class AuditLog:
    def __init__(self, key: bytes | None = None):
        self.key = key
        self.entries: list[dict] = []

    def append(self, record: dict) -> dict:
        prev = self.entries[-1]["hash"] if self.entries else GENESIS
        body = {"seq": len(self.entries), "prev": prev, **record}
        entry = {**body, "hash": hashlib.sha256(_canon(body)).hexdigest()}
        if self.key:
            entry["sig"] = hmac.new(self.key, entry["hash"].encode(), hashlib.sha256).hexdigest()
        self.entries.append(entry)
        return entry

    @property
    def head(self) -> str:
        return self.entries[-1]["hash"] if self.entries else GENESIS

    def to_jsonl(self) -> str:
        return "".join(json.dumps(e) + "\n" for e in self.entries)


def verify_chain(entries: list[dict], key: bytes | None = None) -> int | None:
    """Return None if the chain is intact, else the seq of the first bad entry."""
    prev = GENESIS
    for i, e in enumerate(entries):
        body = {k: v for k, v in e.items() if k not in ("hash", "sig")}
        if e.get("seq") != i or e.get("prev") != prev or hashlib.sha256(_canon(body)).hexdigest() != e.get("hash"):
            return i
        if key is not None:
            good = hmac.new(key, e["hash"].encode(), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(good, e.get("sig", "")):
                return i
        prev = e["hash"]
    return None
