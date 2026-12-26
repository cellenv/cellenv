"""Cellenv's own culture simulator (independent implementation, no vendor code).

Model: each of 64 electrodes on an 8x8 grid fires as a Poisson process with its own
baseline rate. A pulse adds an evoked rate on the stimulated electrode and its grid
neighbours that decays exponentially. Time is virtual unless realtime=True.
"""
from __future__ import annotations

import time

import numpy as np

from ..device import DeviceSpec, SpikeWindow, grid_electrodes
from ..envelope import Pulse

GRID = 8
PITCH_UM = 200.0
DT = 0.001  # 1 ms bins


class SimDevice:
    channel_count = GRID * GRID
    is_simulated = True

    def __init__(self, seed: int = 0, realtime: bool = False, base_rate_hz=(0.5, 5.0),
                 evoked_gain_hz_per_ua: float = 60.0, tau_s: float = 0.02, spread: float = 0.35):
        self.rng = np.random.default_rng(seed)
        self.seed, self.realtime = seed, realtime
        self.base = self.rng.uniform(*base_rate_hz, self.channel_count)
        self.gain, self.tau, self.spread = evoked_gain_hz_per_ua, tau_s, spread
        self._t = 0.0
        self._t0_wall = time.monotonic()
        self._kicks: list[tuple[float, np.ndarray]] = []   # (time, per-channel peak extra rate)
        self._rec_path: str | None = None
        self._rec_events: list[tuple[float, int]] = []
        self._rec_stims: list[tuple[float, int]] = []

    def now(self) -> float:
        return self._t

    def _neighbour_weights(self, channels: list[int]) -> np.ndarray:
        w = np.zeros(self.channel_count)
        for c in channels:
            r, q = divmod(c, GRID)
            for dr in (-1, 0, 1):
                for dq in (-1, 0, 1):
                    rr, qq = r + dr, q + dq
                    if 0 <= rr < GRID and 0 <= qq < GRID:
                        w[rr * GRID + qq] = max(w[rr * GRID + qq], 1.0 if (dr, dq) == (0, 0) else self.spread)
        return w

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
        idx_t, idx_c = np.nonzero(spikes)
        events = [(float(times[i]), int(c)) for i, c in zip(idx_t, idx_c, strict=True)]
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

    def stop_recording(self) -> str | None:
        if not self._rec_path:
            return None
        path = self._rec_path if self._rec_path.endswith(".npz") else self._rec_path + ".npz"
        ev = np.array(self._rec_events, dtype=float).reshape(-1, 2)
        st = np.array(self._rec_stims, dtype=float).reshape(-1, 2)
        np.savez_compressed(path, spike_t=ev[:, 0], spike_ch=ev[:, 1].astype(int),
                            stim_t=st[:, 0], stim_ch=st[:, 1].astype(int))
        self._rec_path = None
        return path

    def info(self) -> dict:
        return {"backend": "sim", "model": "cellenv-poisson-grid/1", "seed": self.seed,
                "channel_count": self.channel_count, "simulated": True}

    def spec(self) -> DeviceSpec:
        """An 8x8 grid at 200 um, the calls this device implements, and the timings the model implies."""
        return DeviceSpec(backend="sim", model="cellenv-poisson-grid/1", channel_count=self.channel_count,
                          is_simulated=True, electrodes=grid_electrodes(GRID, GRID, PITCH_UM),
                          calls=["stim", "observe", "record", "close"],
                          round_trip_ms=None, settle_ms=round(1000 * 3 * self.tau, 3), measured=False,
                          notes=["a simulated device: the layout is the model's grid, and settling is three time "
                                 "constants of the evoked decay, where the evoked rate is 5% of its peak",
                                 "the round trip is whatever this machine takes, so it is measured, not declared"])

    def close(self) -> None:
        pass


class SimBackend:
    name = "sim"

    def __init__(self, **defaults):
        self.defaults = defaults

    def open(self, **options) -> SimDevice:
        return SimDevice(**{**self.defaults, **options})
