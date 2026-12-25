"""Append-only audit log. Each entry carries the hash of the previous one, so any edit, deletion or
reordering breaks the chain. With a key, each entry is also HMAC-signed by whoever writes the log, and names the key
it was signed with, so a key can be replaced without losing the means to check what the old one signed."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from collections.abc import Iterable
from pathlib import Path

GENESIS = "0" * 64


def _canon(d: dict) -> bytes:
    return json.dumps(d, sort_keys=True, separators=(",", ":")).encode()


def key_id(key: bytes) -> str:
    """A short name for a signing key, worked out from the key, so that nobody has to choose one and two keys
    cannot be given the same name by mistake. It does not reveal a random key."""
    return hmac.new(key, b"cellenv-audit-key-id", hashlib.sha256).hexdigest()[:12]


def sign(key: bytes, entry_hash: str) -> str:
    return hmac.new(key, entry_hash.encode(), hashlib.sha256).hexdigest()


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
        if self.key:
            body["key_id"] = key_id(self.key)        # inside the hash: it cannot be taken off with the signature
        entry = {**body, "hash": hashlib.sha256(_canon(body)).hexdigest()}
        if self.key:
            entry["sig"] = sign(self.key, entry["hash"])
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


Keys = bytes | Iterable[bytes] | None


def _keyring(key: Keys) -> list[bytes]:
    return [key] if isinstance(key, bytes) else list(key or ())


def is_signed(entry: dict) -> bool:
    return bool(entry.get("sig") or entry.get("key_id"))


def unknown_key(entry: dict, key: Keys) -> str | None:
    """The id of the key an entry says it was signed with, when it is none of these. It tells a key that is
    missing from a signature that is wrong: `verify_chain` reports the entry either way."""
    kid = entry.get("key_id")
    return kid if kid and kid not in {key_id(k) for k in _keyring(key)} else None


def _signature_holds(entry: dict, keys: list[bytes]) -> bool:
    kid, sig = entry.get("key_id"), entry.get("sig") or ""
    return any(hmac.compare_digest(sign(k, entry["hash"]), sig) for k in keys if kid is None or kid == key_id(k))


def chain_is_intact(entries: list[dict], key: Keys = None, head: str | None = None) -> bool:
    """True when the chain verifies.

    `verify_chain` answers where a log broke, which makes it the one to call when something has gone wrong,
    and the one to get backwards: it returns None for a good log, so `if verify_chain(entries):` reads as
    "if verified" and means the opposite. Where the question is only whether the log holds, ask it this way.
    """
    return verify_chain(entries, key, head) is None


def verify_chain(entries: list[dict], key: Keys = None, head: str | None = None, signed_from: int = 0) -> int | None:
    """Return None if the chain is intact, else the seq of the first bad entry.

    None means intact. For a plain yes or no, `chain_is_intact` says it without the inversion.

    `key` is one key, or every key the log may have been signed with: the current one and those it replaced.
    Each entry must be signed by the key it names; one written before entries named their key, by any of them.
    Without a key only the chain is checked. `signed_from` is for a log that began before it was signed: the
    entries before that seq need no signature.

    A chain cannot show that entries are missing from its end: what is left still links up. Pass the `head`
    recorded elsewhere (a result manifest's `safety.audit_head`) to check that too; a log that is sound but
    does not end there is reported at len(entries), where the next entry should have been.
    """
    keys, prev = _keyring(key), GENESIS
    for i, e in enumerate(entries):
        body = {k: v for k, v in e.items() if k not in ("hash", "sig")}
        if e.get("seq") != i or e.get("prev") != prev or hashlib.sha256(_canon(body)).hexdigest() != e.get("hash"):
            return i
        if e.get("key_id") and not e.get("sig"):          # it says it was signed, and the signature is gone
            return i
        if keys and (i >= signed_from or is_signed(e)) and not _signature_holds(e, keys):
            return i
        prev = e["hash"]
    if head is not None and prev != head:
        return len(entries)
    return None
