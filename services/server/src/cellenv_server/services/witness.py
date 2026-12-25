"""A second record of where the lab audit chain ends, kept where whoever can rewrite the data folder cannot.

A hash chain cannot show that its last entries are gone: what is left still links up, and the database it is in can be
put back to an earlier state. So the head is also appended to a file elsewhere, one JSON line at a time: a share on
another machine, or a file the system lets nobody shorten. Each line commits to every entry before it.

Lines are only added. One that no longer matches the chain stays in the file, so entries written after a cut do not
hide it. Writing happens on its own thread, because the file may be on a network disk and the lab must not wait for it.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from pathlib import Path

from ..core.logging import log

logger = logging.getLogger("cellenv.audit")
RETRY_S = 30.0


class Witness:
    def __init__(self, path: Path):
        self.path = path
        self.error: str | None = None
        self._next: tuple[int, str] | None = None
        self._written = -1
        self._cv = threading.Condition()
        self._stop = False
        self._thread: threading.Thread | None = None

    def create(self) -> bool:
        """Start the file if there is none. False if it was already there."""
        try:
            with open(self.path, "x", encoding="utf-8"):
                return True
        except FileExistsError:
            return False

    def note(self, seq: int, head: str) -> None:
        """Hand over the newest head. Only the newest is written: it stands for those before it."""
        with self._cv:
            if self._next is None or seq > self._next[0]:
                self._next = (seq, head)
            if self._thread is None and not self._stop:
                self._thread = threading.Thread(target=self._run, name="audit-witness", daemon=True)
                self._thread.start()
            self._cv.notify_all()

    def _pending(self) -> bool:
        return self._next is not None and self._next[0] > self._written

    def _run(self) -> None:
        while True:
            with self._cv:
                while not self._pending() and not self._stop:
                    self._cv.wait()
                if not self._pending():
                    return
                seq, head = self._next
            error = self._write(seq, head)
            with self._cv:
                if error is None:
                    self._written = seq
                elif self.error is None:
                    log(logger, logging.ERROR, "the audit witness cannot be written; trying again", path=str(self.path), error=error)
                self.error = error
                self._cv.notify_all()
                if error is not None:
                    if self._stop:
                        return
                    self._cv.wait(RETRY_S)

    def _write(self, seq: int, head: str) -> str | None:
        # The file is never created here: with its disk unmounted, that would start a new one underneath.
        try:
            fd = os.open(self.path, os.O_WRONLY | os.O_APPEND)
            try:
                line = json.dumps({"ts": round(time.time(), 3), "seq": seq, "head": head}) + "\n"
                os.write(fd, (("\n" if self.error else "") + line).encode())      # after a failure, a line may be cut short
                os.fsync(fd)
            finally:
                os.close(fd)
        except OSError as e:
            return str(e)
        return None

    def flush(self, timeout: float = 5.0) -> bool:
        """Wait until the newest head is in the file, or it cannot be written, or the time is up."""
        with self._cv:
            self._cv.wait_for(lambda: not self._pending() or self.error, timeout)
            return not self._pending()

    def close(self) -> None:
        self.flush()
        with self._cv:
            self._stop = True
            self._cv.notify_all()

    def read(self) -> list[dict]:
        """Every line that is whole. Raises OSError if the file cannot be read."""
        lines = []
        for raw in self.path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                d = json.loads(raw)
                lines.append({"ts": float(d["ts"]), "seq": int(d["seq"]), "head": str(d["head"])})
            except (ValueError, KeyError, TypeError):
                continue
        return lines
