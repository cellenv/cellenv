"""Append-only audit log. Each entry carries the hash of the previous one, so any edit, deletion or
reordering breaks the chain. With a key, each entry is also HMAC-signed by the device agent."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from pathlib import Path

GENESIS = "0" * 64


def _canon(d: dict) -> bytes:
    return json.dumps(d, sort_keys=True, separators=(",", ":")).encode()


class AuditLog:
    """With a `path`, every entry is in the file before `append` returns. The guard records before the device is
    touched, so a process that dies in the middle of a run leaves a record of every pulse it let through.

    Each entry is handed to the operating system, which outlives the process but not a power cut: that can lose
    the last moments. The file is synced to disk when the log is closed."""

    def __init__(self, key: bytes | None = None, path: str | Path | None = None):
        self.key = key
        self.entries: list[dict] = []
        self._broken: OSError | None = None
        self._file = open(path, "x", encoding="utf-8") if path is not None else None   # never onto another log  # noqa: SIM115

    def append(self, record: dict) -> dict:
        prev = self.entries[-1]["hash"] if self.entries else GENESIS
        body = {"seq": len(self.entries), "prev": prev, **record}
        entry = {**body, "hash": hashlib.sha256(_canon(body)).hexdigest()}
        if self.key:
            entry["sig"] = hmac.new(self.key, entry["hash"].encode(), hashlib.sha256).hexdigest()
        if self._file is not None:
            self._write(entry)
        self.entries.append(entry)
        return entry

    def _write(self, entry: dict) -> None:
        """Raises if the entry cannot be written, and keeps raising: part of a line may be in the file, and
        nothing may be admitted on a log that no longer records it."""
        if self._broken is not None:
            raise OSError(f"the audit log stopped being writable: {self._broken}")
        try:
            self._file.write(json.dumps(entry) + "\n")
            self._file.flush()
        except OSError as e:
            self._broken = e
            raise

    def close(self) -> None:
        """Sync the file to disk and close it. The entries stay readable; nothing more can be appended to a
        file. Does nothing for a log kept in memory."""
        if self._file is None or self._file.closed:
            return
        try:
            self._file.flush()
            os.fsync(self._file.fileno())
        finally:
            self._broken = self._broken or OSError("the log is closed")
            self._file.close()

    @property
    def head(self) -> str:
        return self.entries[-1]["hash"] if self.entries else GENESIS

    def to_jsonl(self) -> str:
        return "".join(json.dumps(e) + "\n" for e in self.entries)


def chain_is_intact(entries: list[dict], key: bytes | None = None, head: str | None = None) -> bool:
    """True when the chain verifies.

    `verify_chain` answers where a log broke, which makes it the one to call when something has gone wrong,
    and the one to get backwards: it returns None for a good log, so `if verify_chain(entries):` reads as
    "if verified" and means the opposite. Where the question is only whether the log holds, ask it this way.
    """
    return verify_chain(entries, key, head) is None


def verify_chain(entries: list[dict], key: bytes | None = None, head: str | None = None) -> int | None:
    """Return None if the chain is intact, else the seq of the first bad entry.

    None means intact. For a plain yes or no, `chain_is_intact` says it without the inversion.

    A chain cannot show that entries are missing from its end: what is left still links up. Pass the `head`
    recorded elsewhere (a result manifest's `safety.audit_head`) to check that too; a log that is sound but
    does not end there is reported at len(entries), where the next entry should have been.
    """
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
    if head is not None and prev != head:
        return len(entries)
    return None
