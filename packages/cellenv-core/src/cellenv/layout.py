"""Electrode layouts: where the sites of an array sit, by name or from a device's own spec.

A layout is geometry and nothing else -- channel numbers and positions in micrometres -- but geometry is
what an analysis quietly assumes. A template written against an 8x8 grid at 200 um, where every neighbour is
one step away, behaves differently on a linear probe where a site has two neighbours instead of eight, and
differently again on a high-density array where ten sites fit inside the old pitch. The simulator can wear
any of these, so a template can be run against the array it will meet before it meets it.

The names here are the shapes in common use, not any manufacturer's product: a grid, a grid with its corners
left out, a dense grid, a hexagonal array and a linear shank. `from_file` reads a layout out of a device
spec written by `cellenv backend spec --save`, which is how a lab runs against the geometry of its own rig.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .device import Electrode, grid_electrodes


@dataclass(frozen=True)
class Layout:
    """Named geometry: the electrodes of one array, in micrometres from its origin."""
    name: str
    electrodes: tuple[Electrode, ...]
    description: str = ""

    def __post_init__(self) -> None:
        """Sites are the device's channels, so they are numbered 0 upwards in the order they are given.

        A real array may well skip numbers -- the classic 60-channel MEA has no channel 15 because it has no
        corner there -- but a `Device` offers channels 0 to `channel_count - 1` and an envelope's blocked
        channels and a `SpikeWindow`'s counts are read that way. Renumbering here keeps the geometry and
        leaves the index meaning one thing everywhere; what is missing shows as a gap in the positions.
        """
        if any(e.channel != i for i, e in enumerate(self.electrodes)):
            object.__setattr__(self, "electrodes",
                               tuple(Electrode(i, e.x_um, e.y_um) for i, e in enumerate(self.electrodes)))

    @property
    def channel_count(self) -> int:
        return len(self.electrodes)

    @property
    def pitch_um(self) -> float | None:
        """The smallest distance between two sites, which is what a pitch is on any shape of array."""
        if len(self.electrodes) < 2:
            return None
        p = self.positions
        d = np.hypot(p[:, None, 0] - p[None, :, 0], p[:, None, 1] - p[None, :, 1])
        np.fill_diagonal(d, np.inf)
        return round(float(d.min()), 3)

    @property
    def positions(self) -> np.ndarray:
        """An (n, 2) array of site positions, in the order the channels are numbered."""
        return np.array([(e.x_um, e.y_um) for e in self.electrodes], dtype=float)

    def coupling(self, spread: float, reach: float = 1.5) -> np.ndarray:
        """How strongly a pulse on one site is felt on each other site: 1 on itself, `spread` within reach.

        Reach is counted in pitches, so the same number means the same thing on every array: at the default
        1.5 a square grid couples its eight touching neighbours, diagonals included, a hexagonal array its
        six, and a linear shank the one site on either side. It is a crude model of a real array's crosstalk
        and is meant to be: what it has to get right is that geometry decides who hears a pulse.
        """
        p = self.positions
        d = np.hypot(p[:, None, 0] - p[None, :, 0], p[:, None, 1] - p[None, :, 1])
        pitch = self.pitch_um or 1.0
        w = np.where(d <= reach * pitch + 1e-9, spread, 0.0)
        np.fill_diagonal(w, 1.0)
        return w

    def as_dict(self) -> dict:
        return {"name": self.name, "description": self.description,
                "electrodes": [{"channel": e.channel, "x_um": e.x_um, "y_um": e.y_um} for e in self.electrodes]}


def _hex(rings: int, pitch_um: float) -> tuple[Electrode, ...]:
    """A hexagonal array as rings around a centre site, numbered outwards and anticlockwise."""
    sites = [(0, 0)]
    for ring in range(1, rings + 1):
        q, r = ring, 0                                   # start at the ring's east corner
        for dq, dr in ((-1, 1), (-1, 0), (0, -1), (1, -1), (1, 0), (0, 1)):
            for _ in range(ring):
                sites.append((q, r))
                q, r = q + dq, r + dr
        sites = sites[:1] + sites[1:]                    # the walk closes on itself; nothing to trim
    out = []
    for ch, (q, r) in enumerate(sites):
        out.append(Electrode(ch, pitch_um * (q + r / 2.0), pitch_um * r * math.sqrt(3) / 2))
    return tuple(out)


def _named() -> dict[str, Layout]:
    corners = (0, 7, 56, 63)
    return {layout.name: layout for layout in (
        Layout("grid-8x8", tuple(grid_electrodes(8, 8, 200.0)),
               "64 sites on a square grid at 200 um: the shape most templates are written against"),
        Layout("mea-60", tuple(grid_electrodes(8, 8, 200.0, skip=corners)),
               "the same grid with its four corners left out: 60 sites, numbered 0 to 59, with a gap in the "
               "geometry where each corner would be"),
        Layout("hd-16x16", tuple(grid_electrodes(16, 16, 17.5)),
               "256 sites at 17.5 um: ten of them fit inside one pitch of the 200 um grid"),
        Layout("hex-61", _hex(4, 100.0),
               "61 sites on a hexagonal array at 100 um, where a site has six neighbours rather than eight"),
        Layout("probe-32", tuple(grid_electrodes(32, 1, 50.0)),
               "a linear shank: 32 sites 50 um apart in one column, where a site has two neighbours"),
    )}


LAYOUTS: dict[str, Layout] = _named()
DEFAULT = "grid-8x8"


def get(name: str) -> Layout:
    """A named layout, or a layout read from a device spec file if `name` is a path to one."""
    if not isinstance(name, str):
        # `-O layout=99` parses as a number, and a number is neither a name nor a path.
        raise LookupError(f"a layout is named or a path, and {name!r} is of type {type(name).__name__}; known: "
                          f"{', '.join(LAYOUTS)}")
    if name in LAYOUTS:
        return LAYOUTS[name]
    if any(sep in name for sep in ("/", "\\", ".")):
        return from_file(name)
    raise LookupError(f"no layout named {name!r}; known: {', '.join(LAYOUTS)}, or the path of a device spec "
                      f"written by `cellenv backend spec --save`")


def from_file(path: str | Path) -> Layout:
    """The geometry of a device spec on disk, so a run can wear the shape of a particular rig."""
    raw = json.loads(Path(path).read_text())
    if not isinstance(raw, dict) or not raw.get("electrodes"):
        raise ValueError(f"{path} holds no electrodes, so there is no layout in it; write one with "
                         "`cellenv backend spec --save`")
    try:
        sites = tuple(Electrode(int(e["channel"]), float(e["x_um"]), float(e["y_um"]))
                      for e in raw["electrodes"])
    except (KeyError, TypeError, ValueError) as e:
        raise ValueError(f"{path}: every electrode needs channel, x_um and y_um ({e})") from None
    name = str(raw.get("model") or raw.get("backend") or Path(path).stem)
    note = f"read from {path}"
    if any(e.channel != i for i, e in enumerate(sites)):
        note += "; its channel numbers were not 0 upwards, so the sites keep their order and are renumbered"
    return Layout(name, sites, note)
