"""Backend interface. Hardware vendors plug in by implementing Backend and Device."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

import numpy as np

from .envelope import Pulse


@dataclass
class SpikeWindow:
    """Spikes observed in a time window: per-channel counts plus raw (time_s, channel) events."""
    start_s: float
    end_s: float
    counts: np.ndarray            # shape (channel_count,)
    events: list[tuple[float, int]]


def merge_windows(windows: list[SpikeWindow]) -> SpikeWindow:
    """One window from several observed back to back: the counts add up and the events keep their times."""
    if not windows:
        raise ValueError("no windows to merge")
    return SpikeWindow(windows[0].start_s, windows[-1].end_s,
                       np.sum([w.counts for w in windows], axis=0),
                       [e for w in windows for e in w.events])


@dataclass
class Electrode:
    """One electrode: its channel number and where it sits on the array, in micrometres from the array's origin."""
    channel: int
    x_um: float
    y_um: float


CALLS = ("stim", "observe", "record", "close")


@dataclass
class DeviceSpec:
    """What a device says about itself, so a lab can check it is the device and the wiring it believes it has.

    An adapter fills this in from the hardware, not from a datasheet: `electrodes` is the layout as the device
    reports it, `calls` the operations the adapter actually implements, `round_trip_ms` how long a stim and a
    short observe take to come back, and `settle_ms` how long after a pulse the adapter's own data is usable
    again (a blanking window, amplifier recovery). `measured` says whether the two times were measured on this
    device or carried from the adapter's own defaults.
    """
    backend: str
    model: str
    channel_count: int
    is_simulated: bool
    electrodes: list[Electrode]
    calls: list[str]
    round_trip_ms: float | None = None
    settle_ms: float | None = None
    measured: bool = False
    notes: list[str] = field(default_factory=list)

    @property
    def pitch_um(self) -> float | None:
        """The smallest distance between two electrodes, which is the pitch of a regular array."""
        if len(self.electrodes) < 2:
            return None
        best = None
        for i, a in enumerate(self.electrodes):
            for b in self.electrodes[i + 1:]:
                d = ((a.x_um - b.x_um) ** 2 + (a.y_um - b.y_um) ** 2) ** 0.5
                if d > 0 and (best is None or d < best):
                    best = d
        return best

    def as_dict(self) -> dict:
        return {"backend": self.backend, "model": self.model, "channel_count": self.channel_count,
                "is_simulated": self.is_simulated, "calls": list(self.calls or []),
                "electrodes": [{"channel": e.channel, "x_um": e.x_um, "y_um": e.y_um} for e in self.electrodes],
                "pitch_um": self.pitch_um, "round_trip_ms": self.round_trip_ms, "settle_ms": self.settle_ms,
                "measured": self.measured, "notes": list(self.notes or [])}

    @staticmethod
    def from_dict(d: dict) -> DeviceSpec:
        return DeviceSpec(backend=d.get("backend", ""), model=d.get("model", ""),
                          channel_count=int(d.get("channel_count", 0)),
                          is_simulated=bool(d.get("is_simulated", False)),
                          electrodes=[Electrode(int(e["channel"]), float(e["x_um"]), float(e["y_um"]))
                                      for e in d.get("electrodes", [])],
                          calls=list(d.get("calls", [])),
                          round_trip_ms=d.get("round_trip_ms"), settle_ms=d.get("settle_ms"),
                          measured=bool(d.get("measured", False)), notes=list(d.get("notes", [])))


def grid_electrodes(rows: int, cols: int, pitch_um: float, *, origin: tuple[float, float] = (0.0, 0.0),
                    skip: tuple[int, ...] = ()) -> list[Electrode]:
    """A regular grid, numbered row by row, with `skip` channel numbers left out (corners on many arrays)."""
    out, ch = [], 0
    for r in range(rows):
        for c in range(cols):
            if ch not in skip:
                out.append(Electrode(ch, origin[0] + c * pitch_um, origin[1] + r * pitch_um))
            ch += 1
    return out


def _plain_value(value):
    """A number, or an array of them, as JSON can hold it.

    A numpy integer or float is a number everywhere except in `json`, and a result package that cannot be
    written is a run that measured fine and then failed. An array of them -- a firmware an adapter reports
    as `array([1, 2])`, say -- becomes the list it already is. Anything else still raises, because a
    package has to say what it holds and not whatever `str()` makes of it.
    """
    item = getattr(value, "item", None)
    if callable(item):
        try:
            plain = item()
        except ValueError:                  # an array of more than one: it is a list, not a number
            plain = None
        if isinstance(plain, (int, float, str, bool)) or (plain is None and not hasattr(value, "tolist")):
            return plain
    listed = getattr(value, "tolist", None)
    if callable(listed):
        return listed()
    raise TypeError(f"a result package cannot hold {type(value).__name__}")


def _plain_data(data):
    """A summary or an event with every number in it as JSON can hold it, once, at the edge of the run.

    A template may measure in arrays, and what it measured leaves the run by more roads than the result
    package: the events a caller is handed live, the message an agent sends its server, the row that server
    keeps. Converting at each of them is how one of them gets missed, so the runner converts once and
    everything downstream is handed plain data. A value nothing can hold still raises here, where the run
    can say so, rather than wherever it was finally written.
    """
    return json.loads(json.dumps(data, default=_plain_value))


def info_of(device: Device) -> dict:
    """What a device says about itself, as a dict.

    An adapter is someone else's code: `info()` may be missing, may raise, or may answer with something that
    is not a dict at all. None of that is a reason to stop a run that measured fine, so anything unusable
    here reads as an empty answer, which is what it is.
    """
    if not hasattr(device, "info"):
        return {}
    try:
        answer = device.info()
    except Exception:                      # an adapter that cannot describe itself can still stimulate
        return {}
    return dict(answer) if isinstance(answer, dict) else {}


def spec_of(device: Device) -> DeviceSpec:
    """A device's own spec, or what can be made of `info()` for an adapter written before specs existed."""
    if hasattr(device, "spec"):
        return device.spec()
    info = info_of(device)
    calls = [c for c in CALLS if callable(getattr(device, c, None))]
    if callable(getattr(device, "start_recording", None)) and "record" not in calls:
        calls.append("record")
    return DeviceSpec(backend=str(info.get("backend", "")), model=str(info.get("model", "")),
                      channel_count=int(getattr(device, "channel_count", 0)),
                      is_simulated=bool(getattr(device, "is_simulated", False)),
                      electrodes=[], calls=calls,
                      notes=["the adapter reports no spec, so the layout and the timings are unknown"])


@runtime_checkable
class Device(Protocol):
    """An open session on one culture. All times are seconds since session start."""
    channel_count: int
    is_simulated: bool

    def now(self) -> float: ...
    def stim(self, channels: list[int], pulse: Pulse) -> float:
        """Deliver one pulse on the channels; return the delivery time."""
    def observe(self, duration_s: float) -> SpikeWindow:
        """Block for duration_s and return the spikes seen in that window."""
    def start_recording(self, path: str) -> None: ...
    def stop_recording(self) -> str | None: ...
    def info(self) -> dict: ...
    def close(self) -> None: ...
    # Optional, and what `cellenv backend check` reads: see DeviceSpec and spec_of().
    # def spec(self) -> DeviceSpec: ...


@runtime_checkable
class Backend(Protocol):
    name: str
    def open(self, **options) -> Device: ...
