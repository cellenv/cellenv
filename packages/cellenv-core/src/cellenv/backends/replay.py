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

import hashlib
import json
import zipfile
from pathlib import Path

import numpy as np

from ..device import DeviceSpec, SpikeWindow
from ..envelope import Pulse

SPEC_KEY = "device_spec"    # the device spec a recording carries, as JSON, when it has one
SPAN_KEY = "recorded_span"  # [from, to] on the device's clock: the stretch the recording actually covers
EDGE_S = 0.0015             # a window may overrun the recorded end by this much (one bin and a little)


class NotARecording(ValueError):
    """What was handed to the replay adapter is not a recording it can read."""


class CannotStimulate(RuntimeError):
    """A replay has only what was recorded; it cannot deliver a pulse that was never delivered."""


class RecordingExhausted(RuntimeError):
    """A run asked for more than the recording holds, which is a failed run and not a quiet one."""


class ReplayDevice:
    """One pass through a recording, as a device.

    `observe(d)` returns the spikes the recording holds for the next `d` seconds and moves the clock on,
    whatever the wall clock does; a run that asks for more than the recording holds fails with
    `RecordingExhausted` rather than being handed silence that was never recorded. `stim()` raises.
    """
    def __init__(self, path: str | Path, *, channel_count: int | None = None, start_s: float | None = None,
                 allow_short: bool = False):
        # The options are read before anything else, so `-O start_s=abc` is answered here and not by a
        # window half way through a run.
        if start_s is not None:
            try:
                start_s = float(start_s)
            except (TypeError, ValueError):
                raise NotARecording(f"start_s is a time in seconds, and {start_s!r} is not one") from None
            if not np.isfinite(start_s):
                raise NotARecording(f"start_s is a time in seconds, and {start_s!r} is not a finite one")
        if channel_count is not None:
            try:
                if float(channel_count) != int(float(channel_count)):
                    raise NotARecording(f"channel_count is a whole number of channels, and {channel_count!r} "
                                        "is not one")
                channel_count = int(float(channel_count))
            except NotARecording:
                raise
            except (TypeError, ValueError):
                raise NotARecording(f"channel_count is a whole number of channels, and {channel_count!r} is "
                                    "not one") from None
        self.path, data = _load(Path(path))
        self.digest = _digest(self.path)
        self.spike_t: np.ndarray = data["spike_t"]
        self.spike_ch: np.ndarray = data["spike_ch"]
        self.stim_t: np.ndarray = data["stim_t"]
        self.stim_ch: np.ndarray = data["stim_ch"]
        self._spec: dict | None = data["spec"]
        # Two different things: nothing is delivered to anything by a replay, and the data in it may still
        # have come from a living culture. `is_simulated` answers the second, because that is what a result
        # package means by it; what a replay cannot do is said by `calls`, which has no "stim".
        self.is_simulated = bool((self._spec or {}).get("is_simulated", False))
        count = channel_count or (self._spec or {}).get("channel_count")
        # Without a spec the recording says how many channels it saw, not how many the array had: a channel
        # that never fired leaves no trace. It is a floor, and `spec()` says so.
        self._counted = count is None
        self.channel_count = int(count or (int(self.spike_ch.max()) + 1 if self.spike_ch.size else 1))
        seen = int(self.spike_ch.max()) + 1 if self.spike_ch.size else 0
        if self.channel_count < seen:
            # Silently dropping the spikes above the count would be a quieter culture than was recorded.
            raise NotARecording(
                f"{self.path.name} holds spikes on channels up to {seen - 1} and this asks for "
                f"{self.channel_count} channels, which would drop the rest; a replay hands back the whole "
                "recording or none of it")
        # The recording's own clock, so a replay's times are the recorded times: a device session starts at
        # 0 and so does a replay of one. A recording whose events start before 0 keeps its earliest event.
        span = data["span"]
        events = [a.min() for a in (self.spike_t, self.stim_t) if a.size]
        earliest = float(min(events)) if events else 0.0
        self.start_s = (span[0] if span is not None else min(0.0, earliest)) if start_s is None else start_s
        # How far the recording reaches. With a span the recorder wrote, that is the truth, silence at the
        # end included; without one it is the last spike, which is a floor -- so `spans_recorded` says which,
        # and a run that reads past it is told rather than handed quiet windows.
        self.spans_recorded = span is not None
        last = float(self.spike_t.max()) if self.spike_t.size else self.start_s
        self.end_s = span[1] if span is not None else last
        self.allow_short = allow_short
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
        """The recorded spikes of the next `duration_s`, on the recording's own clock.

        Past the end of the recording this raises, because quiet windows would come back through the same
        analysis as a real answer: a two second recording asked for twenty seconds gives a tenth of the
        firing rate and no sign that anything was wrong. `allow_short=True` returns the quiet windows
        instead, for a caller that means to read the edge.
        """
        start, end = self._t, self._t + duration_s
        if end > self.end_s + EDGE_S and not self.allow_short:
            self._t = end
            self.exhausted = True
            older = ("" if self.spans_recorded else
                     " up to its last spike, which is all a recording made before spans were stored says")
            raise RecordingExhausted(
                f"{self.path.name} holds {self.end_s - self.start_s:.3f} s{older} and this run has read to "
                f"{end - self.start_s:.3f} s. A shorter run would be answered from the recording; the rest "
                "would be answered with silence that was never recorded. To read past the end on purpose, "
                "open it with -O allow_short=true")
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
        if self.spans_recorded:
            payload[SPAN_KEY] = np.array([self.start_s, self.end_s], dtype=float)
        if self._spec is not None:
            payload[SPEC_KEY] = np.array(json.dumps(self._spec))
        np.savez_compressed(out, **payload)
        self._rec_path = None
        return out

    def info(self) -> dict:
        # The file's name and the digest of its bytes, not where it sat: a result package is made to be
        # shared, and a path carries whoever's home directory it was read from. The digest is what another
        # lab can check a recording against anyway.
        return {"backend": "replay", "model": self.model, "source": self.path.name,
                "source_sha256": self.digest,
                "channel_count": self.channel_count, "simulated": self.is_simulated,
                "recorded_s": round(self.end_s - self.start_s, 6),
                "recorded_span_known": self.spans_recorded, "allow_short": self.allow_short,
                "spikes": int(self.spike_t.size),
                "pulses": int(self.stim_t.size), "played_s": round(max(0.0, self._t - self.start_s), 6),
                "exhausted": self.exhausted}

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
        spec.is_simulated, spec.measured = self.is_simulated, False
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
                         ["the recording carries no device spec, so the layout is unknown, the channel "
                          "count is what the spikes show, which is a floor, and whether the data came from "
                          "a culture or a simulator is not recorded -- it is not reported as simulated"] ),
                      *( [] if self.spans_recorded else
                         ["the recording does not say how long it covers, so its end is its last spike"] ),
                      *( ["the channel count comes from the spikes in the recording, so a site that never "
                          "fired is not counted"] if self._counted and self._spec else [] )]
        return spec

    def close(self) -> None:
        pass


def _digest(path: Path) -> str:
    """sha256 of the recording, so a result says which recording it came from without saying where."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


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
            span = None
            if SPAN_KEY in z:
                pair = np.asarray(z[SPAN_KEY], dtype=float).reshape(-1)
                if pair.size != 2 or not np.isfinite(pair).all() or pair[1] < pair[0]:
                    raise NotARecording(f"{path} has a {SPAN_KEY} that is not a [from, to] pair: {list(pair)}")
                span = (float(pair[0]), float(pair[1]))
            out = {"spike_t": np.asarray(z["spike_t"], dtype=float),
                   "spike_ch": np.asarray(z["spike_ch"], dtype=float),
                   "stim_t": np.asarray(z["stim_t"], dtype=float) if "stim_t" in z else np.empty(0),
                   "stim_ch": np.asarray(z["stim_ch"], dtype=float) if "stim_ch" in z else np.empty(0),
                   "spec": spec, "span": span}
            _check(path, out)
            return path, out
    except NotARecording:
        raise
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as e:
        raise NotARecording(f"{path} could not be read as a recording: {e}") from None


def _check(path: Path, data: dict) -> None:
    """A recording is checked when it is opened, not halfway through a run that is already going."""
    for ts, chs, what in (("spike_t", "spike_ch", "spike"), ("stim_t", "stim_ch", "pulse")):
        t_arr, c_arr = data[ts], data[chs]
        if t_arr.ndim != 1 or c_arr.ndim != 1:
            raise NotARecording(f"{path} stores {what} times and channels as arrays of more than one "
                                f"dimension; cellenv writes one value per {what}")
        if t_arr.size != c_arr.size:
            raise NotARecording(f"{path} has {t_arr.size} {what} time(s) and {c_arr.size} channel(s); "
                                f"every {what} needs both")
        if t_arr.size and not np.isfinite(t_arr).all():
            raise NotARecording(f"{path} has {what} times that are not numbers (nan or inf), so no window "
                                "of it can be read")
        if c_arr.size and (not np.isfinite(c_arr).all() or (c_arr < 0).any()
                           or (c_arr != np.floor(c_arr)).any()):
            raise NotARecording(f"{path} has {what} channels that are not whole numbers from 0 upwards")


class ReplayBackend:
    name = "replay"
    device_class = ReplayDevice

    def __init__(self, **defaults):
        self.defaults = defaults

    def open(self, **options) -> ReplayDevice:
        opts = {**self.defaults, **options}
        if "path" not in opts:
            raise NotARecording("the replay backend needs a recording: -O path=run/spikes.npz")
        return ReplayDevice(**opts)
