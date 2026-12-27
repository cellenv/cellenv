"""Cellenv's own culture simulator (independent implementation, no vendor code).

Model: each electrode of an array fires as a Poisson process with its own baseline rate. A pulse adds an
evoked rate on the stimulated electrode and the sites near it that decays exponentially. Time is virtual
unless realtime=True.

The array is a layout (see `cellenv.layout`), an 8x8 grid at 200 um by default and any of the named shapes
or a lab's own device spec with `-O layout=...`. Geometry decides who hears a pulse, so a template written
against eight touching neighbours can be run against a linear shank's two, or against the same eight at a
tenth of the pitch on a dense array, before it meets one.
"""
from __future__ import annotations

import json
import math
import time

import numpy as np

from .. import layout as layouts
from ..device import DeviceSpec, SpikeWindow
from ..envelope import Pulse
from . import replay

GRID = 8
PITCH_UM = 200.0
DT = 0.001  # 1 ms bins


class SimDevice:
    is_simulated = True

    def __init__(self, seed: int = 0, realtime: bool = False, base_rate_hz=(0.5, 5.0),
                 evoked_gain_hz_per_ua: float = 60.0, tau_s: float = 0.02, spread: float = 0.35,
                 layout: str | layouts.Layout = layouts.DEFAULT):
        # The numbers are checked here, where the operator can still be told which option was wrong; a
        # value that is not a number fails somewhere further in otherwise, with the library's own words.
        evoked_gain_hz_per_ua, tau_s, spread = (
            _number(n, v) for n, v in (("evoked_gain_hz_per_ua", evoked_gain_hz_per_ua),
                                       ("tau_s", tau_s), ("spread", spread)))
        base_rate_hz = _pair("base_rate_hz", base_rate_hz)
        self.layout = layout if isinstance(layout, layouts.Layout) else layouts.get(layout)
        self.channel_count = self.layout.channel_count
        self.rng = np.random.default_rng(seed)
        self.seed, self.realtime = seed, realtime
        self.base = self.rng.uniform(*base_rate_hz, self.channel_count)
        self.gain, self.tau, self.spread = evoked_gain_hz_per_ua, tau_s, spread
        self._coupling = self.layout.coupling(spread)
        self._t = 0.0
        self._t0_wall = time.monotonic()
        self._kicks: list[tuple[float, np.ndarray]] = []   # (time, per-channel peak extra rate)
        self._rec_path: str | None = None
        self._rec_from = 0.0
        self._rec_events: list[tuple[float, int]] = []
        self._rec_stims: list[tuple[float, int]] = []

    def now(self) -> float:
        return self._t

    def _neighbour_weights(self, channels: list[int]) -> np.ndarray:
        """What each site hears of a pulse on `channels`: the layout decides, and the loudest claim wins."""
        if not channels:
            return np.zeros(self.channel_count)
        return self._coupling[list(channels)].max(axis=0)

    def stim(self, channels: list[int], pulse: Pulse) -> float:
        t = self._t
        peak = self._neighbour_weights(channels) * self.gain * pulse.amplitude_ua * (pulse.width_us / 200.0)
        self._kicks.append((t, peak))
        if self._rec_path:
            self._rec_stims += [(t, c) for c in channels]
        return t

    def observe(self, duration_s: float) -> SpikeWindow:
        n = max(1, int(round(duration_s / DT)))  # noqa: RUF046 (numpy floats)
        start = self._t
        times = start + DT * np.arange(n)
        rate = np.tile(self.base, (n, 1))
        self._kicks = [(tk, pk) for tk, pk in self._kicks if start - tk < 10 * self.tau]
        for tk, pk in self._kicks:
            dt = times - tk
            decay = np.where(dt >= 0, np.exp(-np.clip(dt, 0, None) / self.tau), 0.0)
            rate += decay[:, None] * pk[None, :]
        spikes = self.rng.poisson(rate * DT)
        # One event per spike, not one per bin that had any: two spikes in the same millisecond on the same
        # channel are two events. Otherwise `counts` and `events` disagree, and a recording of the events --
        # which is what a replay reads back -- quietly holds fewer spikes than the run it came from.
        idx_t, idx_c = np.nonzero(spikes)
        repeats = spikes[idx_t, idx_c]
        events = [(float(times[i]), int(c))
                  for i, c in zip(np.repeat(idx_t, repeats), np.repeat(idx_c, repeats), strict=True)]
        self._t = start + n * DT
        if self.realtime:
            lag = (self._t0_wall + self._t) - time.monotonic()
            if lag > 0:
                time.sleep(lag)
        if self._rec_path:
            self._rec_events += events
        return SpikeWindow(start, self._t, spikes.sum(axis=0), events)

    def start_recording(self, path: str) -> None:
        self._rec_path, self._rec_events, self._rec_stims = path, [], []
        self._rec_from = self._t

    def stop_recording(self) -> str | None:
        if not self._rec_path:
            return None
        path = self._rec_path if self._rec_path.endswith(".npz") else self._rec_path + ".npz"
        ev = np.array(self._rec_events, dtype=float).reshape(-1, 2)
        st = np.array(self._rec_stims, dtype=float).reshape(-1, 2)
        # The spec goes in with the spikes: a recording that knows which array it came from can be replayed
        # on that array's geometry instead of on a channel count guessed from what happened to fire.
        # The stretch of time the recording covers, which the last spike does not say: a quiet channel can
        # leave seconds of recorded silence at the end, and a replay has to know that silence was recorded
        # rather than invented.
        np.savez_compressed(path, spike_t=ev[:, 0], spike_ch=ev[:, 1].astype(int),
                            stim_t=st[:, 0], stim_ch=st[:, 1].astype(int),
                            **{replay.SPAN_KEY: np.array([self._rec_from, self._t], dtype=float),
                               replay.SPEC_KEY: np.array(json.dumps(self.spec().as_dict()))})
        self._rec_path = None
        return path

    @property
    def model(self) -> str:
        """`cellenv-poisson-grid/1` on the default array, and the layout's own name on any other."""
        return "cellenv-poisson-grid/1" if self.layout.name == layouts.DEFAULT \
            else f"cellenv-poisson-{self.layout.name}/1"

    def info(self) -> dict:
        return {"backend": "sim", "model": self.model, "seed": self.seed, "layout": self.layout.name,
                "channel_count": self.channel_count, "simulated": True}

    def spec(self) -> DeviceSpec:
        """The array this device is wearing, the calls it implements, and the timings the model implies."""
        return DeviceSpec(backend="sim", model=self.model, channel_count=self.channel_count,
                          is_simulated=True, electrodes=list(self.layout.electrodes),
                          calls=["stim", "observe", "record", "close"],
                          round_trip_ms=None, settle_ms=round(1000 * 3 * self.tau, 3), measured=False,
                          notes=[f"a simulated device on the {self.layout.name} layout: "
                                 f"{self.layout.description}",
                                 "settling is three time constants of the evoked decay, where the evoked rate "
                                 "is 5% of its peak",
                                 "the round trip is whatever this machine takes, so it is measured, not declared"])

    def close(self) -> None:
        pass


def _number(name: str, value) -> float:
    """One finite number, or the name of the option that is not one."""
    try:
        out = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} is a number, and {value!r} is not one") from None
    if not math.isfinite(out):
        raise ValueError(f"{name} is a number, and {value!r} is not a finite one")
    return out


def _pair(name: str, value) -> tuple[float, float]:
    """The low and high of a range, as two numbers in order."""
    try:
        lo, hi = value
    except (TypeError, ValueError):
        raise ValueError(f"{name} is a low and a high, like (0.5, 5.0), and {value!r} is not") from None
    lo, hi = _number(f"{name} low", lo), _number(f"{name} high", hi)
    if hi < lo:
        raise ValueError(f"{name} is a low and a high, and {value!r} has them the other way round")
    return lo, hi


class SimBackend:
    name = "sim"
    device_class = SimDevice      # the options it takes, for a message about one it does not

    def __init__(self, **defaults):
        self.defaults = defaults

    def open(self, **options) -> SimDevice:
        return SimDevice(**{**self.defaults, **options})
