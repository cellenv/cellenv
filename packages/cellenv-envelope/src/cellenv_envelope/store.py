"""Per-culture cumulative charge, kept across jobs. In memory, optionally persisted as JSON lines."""
from __future__ import annotations
import json
import time
from collections import defaultdict
from pathlib import Path


def _day(ts: float) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(ts))


class CultureStore:
    def __init__(self, path: str | None = None):
        self.path = Path(path) if path else None
        self._charge: dict[tuple[str, str], float] = defaultdict(float)
        if self.path and self.path.exists():
            for line in self.path.read_text().splitlines():
                r = json.loads(line)
                self._charge[(r["culture"], r["day"])] += r["charge_nc"]

    def charge_on(self, culture: str, wall_ts: float) -> float:
        return self._charge[(culture, _day(wall_ts))]

    def add(self, culture: str, wall_ts: float, charge_nc: float) -> None:
        day = _day(wall_ts)
        self._charge[(culture, day)] += charge_nc
        if self.path:
            with open(self.path, "a") as f:
                f.write(json.dumps({"culture": culture, "day": day, "charge_nc": charge_nc}) + "\n")

    def snapshot(self) -> "CultureStore":
        s = CultureStore()
        s._charge = defaultdict(float, self._charge)
        return s
