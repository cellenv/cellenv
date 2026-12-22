"""Per-culture cumulative charge, kept across jobs. In memory, optionally persisted as JSON lines.

A persisted store may be open in several processes at once (two `cellenv run`s on one culture, say), so what
it holds in memory is only a copy of the file. Every read catches up with the file first, and `spend` checks
the cap and records the charge under one lock, so two processes cannot both take the last of a budget."""
from __future__ import annotations

import json
import os
import threading
import time
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

try:
    import fcntl
except ImportError:                 # Windows
    fcntl = None
    import msvcrt


def _day(ts: float) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(ts))


@contextmanager
def _file_lock(path: Path) -> Iterator[None]:
    """Exclusive across processes. The lock is a file beside the ledger, and is released if its holder dies.
    A lock that cannot be taken raises, so the pulse asking for it is not delivered."""
    with open(path, "a+b") as f:
        if fcntl is not None:
            fcntl.flock(f, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)
        else:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)      # retries for about ten seconds, then raises
            try:
                yield
            finally:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


class CultureStore:
    def __init__(self, path: str | None = None):
        self.path = Path(path) if path else None
        self._charge: dict[tuple[str, str], float] = defaultdict(float)
        self._read = 0                      # bytes of the file already counted in _charge
        self._mutex = threading.RLock()
        if self.path and self.path.exists():
            with self._locked():
                pass

    @contextmanager
    def _locked(self) -> Iterator[None]:
        """Hold the store, and the file if there is one, with everything other processes wrote counted."""
        with self._mutex:
            if self.path is None:
                yield
                return
            with _file_lock(self.path.with_name(self.path.name + ".lock")):
                self._catch_up()
                yield

    def _catch_up(self) -> None:
        size = self.path.stat().st_size if self.path.exists() else 0
        if size < self._read:               # replaced by a shorter file: count it again from the start
            self._charge.clear()
            self._read = 0
        if size == self._read:
            return
        with open(self.path, "rb") as f:
            f.seek(self._read)
            data = f.read()
        rows = [json.loads(line) for line in data.splitlines() if line.strip()]   # a damaged ledger raises
        for r in rows:
            self._charge[(r["culture"], r["day"])] += r["charge_nc"]
        self._read += len(data)

    def _append(self, culture: str, day: str, charge_nc: float) -> None:
        if self.path:
            line = (json.dumps({"culture": culture, "day": day, "charge_nc": charge_nc}) + "\n").encode()
            with open(self.path, "a+b") as f:
                if f.seek(0, os.SEEK_END):
                    f.seek(-1, os.SEEK_END)
                    if f.read(1) != b"\n":  # a last line without its newline, from an editor
                        line = b"\n" + line
                f.write(line)
            self._read += len(line)
        self._charge[(culture, day)] += charge_nc

    def charge_on(self, culture: str, wall_ts: float) -> float:
        with self._locked():
            return self._charge.get((culture, _day(wall_ts)), 0.0)

    def add(self, culture: str, wall_ts: float, charge_nc: float) -> None:
        """Record charge that has already been applied, whatever the cap says."""
        with self._locked():
            self._append(culture, _day(wall_ts), charge_nc)

    def spend(self, culture: str, wall_ts: float, charge_nc: float, cap_nc: float | None = None) -> bool:
        """Record the charge if the day's total stays within the cap, as one step. False records nothing."""
        with self._locked():
            day = _day(wall_ts)
            if cap_nc is not None and self._charge.get((culture, day), 0.0) + charge_nc > cap_nc + 1e-9:
                return False
            self._append(culture, day, charge_nc)
            return True

    def snapshot(self) -> CultureStore:
        s = CultureStore()
        with self._locked():
            s._charge = defaultdict(float, self._charge)
        return s
