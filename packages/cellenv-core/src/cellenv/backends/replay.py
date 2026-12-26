"""Replay: a device that hands back a recording, so an analysis can be run again without a culture.

A recording made by `start_recording` -- spike times and channels, and the times a pulse was delivered --
is enough to answer `observe()`, and answering `observe()` is most of what a device does. So a run can be
done again over the same spikes: the same template, the same analysis, the same result package, with
nothing delivered to anything. That is what makes a result checkable by someone who was not there, and what
makes a change to an analysis answerable -- run it over yesterday's recording and see what moves.

What a replay cannot do is stimulate. `stim()` raises rather than pretending: the pulses in the recording
already happened, at the times the recording says, and a template asking for a different one is asking for
an experiment, not for a replay. A template that only observes runs unchanged; one that stimulates stops
with the reason, which is the honest answer.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from ..device import DeviceSpec, SpikeWindow
from ..envelope import Pulse

SPEC_KEY = "device_spec"    # the device spec a recording carries, as JSON, when it has one


class NotARecording(ValueError):
    """What was handed to the replay adapter is not a recording it can read."""


class CannotStimulate(RuntimeError):
    """A replay has only what was recorded; it cannot deliver a pulse that was never delivered."""


class ReplayDevice:
    """One pass through a recording, as a device.

    `observe(d)` returns the spikes the recording holds for the next `d` seconds and moves the clock on,
    whatever the wall clock does; past the end of the recording the windows come back empty and say so, so
    a template that asks for more than was recorded gets quiet data rather than a crash. `stim()` raises.
    """
    is_simulated = True      # nothing is delivered to anything, so a check does not ask for a confirmation

    def __init__(self, path: str | Path, *, channel_count: int | None = None, start_s: float | None = None):
        self.path, data = _load(Path(path))
        self.spike_t: np.ndarray = data["spike_t"]
        self.spike_ch: np.ndarray = data["spike_ch"]
        self.stim_t: np.ndarray = data["stim_t"]
        self.stim_ch: np.ndarray = data["stim_ch"]
        self._spec: dict | None = data["spec"]
        count = channel_count or (self._spec or {}).get("channel_count")
        # Without a spec the recording says how many channels it saw, not how many the array had: a channel
        # that never fired leaves no trace. It is a floor, and `spec()` says so.
        self._counted = count is None
        self.channel_count = int(count or (int(self.spike_ch.max()) + 1 if self.spike_ch.size else 1))
        # The recording's own clock, so a replay's times are the recorded times: a device session starts at
        # 0 and so does a replay of one. A recording whose events start before 0 keeps its earliest event.
        events = [a.min() for a in (self.spike_t, self.stim_t) if a.size]
        earliest = float(min(events)) if events else 0.0
        self.start_s = min(0.0, earliest) if start_s is None else start_s
        self.end_s = float(self.spike_t.max()) if self.spike_t.size else self.start_s
        self._t = self.start_s
        self.exhausted = False
        self._order = np.argsort(self.spike_t, kind="stable")
        self._sorted_t = self.spike_t[self._order]
        self._rec_path: str | None = None

    def now(self) -> float:
        return self._t

    def stim(self, channels: list[int], pulse: Pulse) -> float:
        raise CannotStimulate(
            f"{self.path.name} is a recording, so it cannot stimulate; its "
            f"{self.stim_t.size} pulse{'' if self.stim_t.size == 1 else 's'} "
            "went out when it was made. Run the template on a device, or use one that only observes")

    def observe(self, duration_s: float) -> SpikeWindow:
        """The recorded spikes of the next `duration_s`, on the recording's own clock."""
        start, end = self._t, self._t + duration_s
        lo, hi = np.searchsorted(self._sorted_t, (start, end))
        idx = self._order[lo:hi]
        counts = np.bincount(self.spike_ch[idx].astype(int), minlength=self.channel_count)[:self.channel_count]
        events = [(float(t), int(c)) for t, c in zip(self.spike_t[idx], self.spike_ch[idx], strict=True)
                  if c < self.channel_count]
        self._t = end
        if end > self.end_s:
            self.exhausted = True
        return SpikeWindow(start, end, counts, events)

    def pulses(self) -> list[tuple[float, int]]:
        """The pulses the recording holds: when, and on which channel. What a replay cannot deliver again."""
        return [(float(t), int(c)) for t, c in zip(self.stim_t, self.stim_ch, strict=True)]

    def start_recording(self, path: str) -> None:
        self._rec_path = path       # a copy of a recording is a copy; nothing new is observed

    def stop_recording(self) -> str | None:
        if not self._rec_path:
            return None
        out = self._rec_path if self._rec_path.endswith(".npz") else self._rec_path + ".npz"
        payload = {"spike_t": self.spike_t, "spike_ch": self.spike_ch.astype(int),
                   "stim_t": self.stim_t, "stim_ch": self.stim_ch.astype(int)}
        if self._spec is not None:
            payload[SPEC_KEY] = np.array(json.dumps(self._spec))
        np.savez_compressed(out, **payload)
        self._rec_path = None
        return out

    def info(self) -> dict:
        return {"backend": "replay", "model": self.model, "source": str(self.path),
                "channel_count": self.channel_count, "simulated": True,
                "recorded_s": round(self.end_s - self.start_s, 6), "spikes": int(self.spike_t.size),
                "pulses": int(self.stim_t.size), "exhausted": self.exhausted}

    @property
    def model(self) -> str:
        recorded = (self._spec or {}).get("model")
        return f"cellenv-replay/1 of {recorded}" if recorded else "cellenv-replay/1"

    def spec(self) -> DeviceSpec:
        """What the recording says the device was, with what a replay can and cannot do."""
        spec = DeviceSpec.from_dict(self._spec) if self._spec else DeviceSpec(
            backend="replay", model=self.model, channel_count=self.channel_count, is_simulated=True,
            electrodes=[], calls=[])
        spec.backend, spec.model = "replay", self.model
        spec.is_simulated, spec.measured = True, False
        spec.channel_count = self.channel_count
        spec.calls = ["observe", "record", "close"]     # no stim: see CannotStimulate
        spec.round_trip_ms, spec.settle_ms = None, spec.settle_ms if self._spec else None
        n = self.stim_t.size
        spec.notes = [f"a replay of {self.path.name}: {self.spike_t.size} spikes over "
                      f"{self.end_s - self.start_s:.3f} s, and {n} pulse{'' if n == 1 else 's'} that cannot "
                      f"be delivered again",
                      *(["the settling time is what the recorded device declared, not something a replay can "
                         "show: nothing here is measured on a device"] if self._spec and spec.settle_ms
                        else []),
                      *( [] if self._spec else
                         ["the recording carries no device spec, so the layout is unknown and the channel "
                          "count is what the spikes show, which is a floor"] ),
                      *( ["the channel count comes from the spikes in the recording, so a site that never "
                          "fired is not counted"] if self._counted and self._spec else [] )]
        return spec

    def close(self) -> None:
        pass


def _load(path: Path) -> tuple[Path, dict]:
    """Spikes, pulses and any device spec, from a recording or from a run folder that holds one."""
    if path.is_dir():
        found = sorted(path.glob("*.npz")) or sorted(path.glob("**/*.npz"))
        if not found:
            raise NotARecording(f"{path} holds no .npz recording; point at the file, or at a run folder "
                                "whose template recorded one")
        path = found[0]
    if not path.exists():
        raise NotARecording(f"no recording at {path}")
    try:
        with np.load(path, allow_pickle=False) as z:
            missing = [k for k in ("spike_t", "spike_ch") if k not in z]
            if missing:
                raise NotARecording(f"{path} is not a cellenv recording: it has no {' or '.join(missing)}")
            spec = None
            if SPEC_KEY in z:
                spec = json.loads(str(z[SPEC_KEY]))
            return path, {"spike_t": np.asarray(z["spike_t"], dtype=float),
                          "spike_ch": np.asarray(z["spike_ch"], dtype=float),
                          "stim_t": np.asarray(z["stim_t"], dtype=float) if "stim_t" in z else np.empty(0),
                          "stim_ch": np.asarray(z["stim_ch"], dtype=float) if "stim_ch" in z else np.empty(0),
                          "spec": spec}
    except NotARecording:
        raise
    except (OSError, ValueError) as e:
        raise NotARecording(f"{path} could not be read as a recording: {e}") from None


class ReplayBackend:
    name = "replay"

    def __init__(self, **defaults):
        self.defaults = defaults

    def open(self, **options) -> ReplayDevice:
        opts = {**self.defaults, **options}
        if "path" not in opts:
            raise NotARecording("the replay backend needs a recording: -O path=run/spikes.npz")
        return ReplayDevice(**opts)
