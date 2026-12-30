"""Templates: declarative, versioned experiments that run on any backend."""
from __future__ import annotations

import time
from collections.abc import Callable
from typing import ClassVar, Generic, TypeVar

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from .device import Device, DeviceSpec, SpikeWindow, merge_windows, spec_of
from .envelope import Envelope, Guard, Pulse


class TemplateConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    baseline_s: float = Field(10.0, ge=0, le=600, description="Spontaneous activity recorded before and after the run")
    record: bool = Field(False, description="Save a spike/stim recording file")

    def estimate_duration_s(self) -> float:
        return 2 * self.baseline_s


C = TypeVar("C", bound=TemplateConfig)


_NOTHING_LEFT = 1e-9                  # shorter than any device records: the rest of a sliced observation
MAX_STOP_S = 2.0
"""How long a stop may take. An observation longer than this is taken in slices, so a cancel, a lease
ending or the server shutting down is seen within this many seconds instead of at the end of a ten-minute
recording. Each slice is a separate call to the device, which is what the device does anyway between
observations; the window a template receives is the same either way."""


class Cancelled(Exception):
    """Raised inside a run when a cancel was requested; the runner stops at the next stim or observe."""


class GuardedDevice:
    """The device as a template sees it, `ctx.device`. Stimulating and observing go through the run's context,
    so the guard and a cancel apply here as they do to `ctx.stim`; the rest of the `Device` interface is passed
    on. Anything else the backend's object has is not reachable, because nothing here could check it.

    In one process this stops a mistake, not an attack: a template is Python beside the guard, and code that sets
    out to reach the device can. `LocalRunner(isolate=True)` runs it in a process that holds neither."""

    def __init__(self, device: Device, ctx: RunContext):
        self._device, self._ctx = device, ctx
        self.channel_count, self.is_simulated = device.channel_count, device.is_simulated

    def now(self) -> float:
        return self._device.now()

    def stim(self, channels: list[int], pulse: Pulse) -> float:
        return self._ctx.stim(channels, pulse)

    def observe(self, duration_s: float) -> SpikeWindow:
        return self._ctx.observe(duration_s)

    def start_recording(self, path: str) -> None:
        self._device.start_recording(path)

    def stop_recording(self) -> str | None:
        return self._device.stop_recording()

    def info(self) -> dict:
        return self._device.info()

    def spec(self) -> DeviceSpec:
        """The device's own spec, read from the device and not from this wrapper.

        Without this, `spec_of` would fall back to listing the calls this wrapper happens to define, which
        says what a template can reach and not what the adapter implements."""
        return spec_of(self._device)

    def close(self) -> None:
        raise RuntimeError("the runner closes the device when the run ends; a template must not")


class RunContext:
    """What a template sees while running: guarded stimulation, observation and event output.

    `on_event` receives every event as it happens (progress streams, agents); `should_stop` is polled
    before each stimulation and observation, and inside a long observation every `max_stop_s`, so a cancel
    takes effect within that time and never in the middle of a pulse."""

    def __init__(self, device: Device, config: TemplateConfig, guard: Guard,
                 on_event: Callable[[dict], None] | None = None,
                 should_stop: Callable[[], bool] | None = None, max_stop_s: float = MAX_STOP_S,
                 windows: bool = True):
        if not max_stop_s > 0:
            raise ValueError(f"max_stop_s must be more than 0, got {max_stop_s}")
        self.max_stop_s = max_stop_s
        self._device, self.config = device, config
        self.device = GuardedDevice(device, self)
        self.ledger = guard
        self.events: list[dict] = []
        self._on_event, self._should_stop = on_event, should_stop
        self._windows = windows            # whether each observation is reported as it happens
        self._window_n = 0                 # how many observations this run has taken
        self._stims = 0                    # how many pulses have been delivered
        self._stims_said = 0               # how many had been delivered when the last window was reported

    def _check_stop(self) -> None:
        if self._should_stop is None:
            return
        why = self._should_stop()           # True, or a reason string such as "LEASE_EXPIRED: ..."
        if why:
            raise Cancelled(why if isinstance(why, str) else "CANCELLED: stopped on request")

    def stim(self, channels: list[int], pulse: Pulse) -> float:
        self._check_stop()
        entry = self.ledger.admit(self._device.now(), list(channels), pulse)   # raises before the device is touched
        try:
            t = self._device.stim(list(channels), pulse)
        except Exception as e:
            self.ledger.stim_failed(entry, e)
            raise
        self.ledger.stim_delivered(entry, t)
        self._stims += 1
        return t

    def observe(self, duration_s: float) -> SpikeWindow:
        """Record for duration_s. Longer than `max_stop_s` it is taken in slices, so a stop is seen within
        that time; what comes back is the same window as one call would give.

        Every window is reported as it happens, with the spikes each electrode saw, how long the device
        took to answer beyond the recording itself, and whether a pulse was delivered since the last one.
        A screen can then draw the electrodes, the window totals and the round trip against one clock
        rather than three guesses at one."""
        self._check_stop()
        started = time.perf_counter()
        if duration_s <= self.max_stop_s:
            out = self._device.observe(duration_s)
        else:
            windows, left = [], duration_s
            while left > _NOTHING_LEFT:
                step = min(self.max_stop_s, left)
                windows.append(self._device.observe(step))
                left -= step
                if left > _NOTHING_LEFT:
                    self._check_stop()      # a cancel here throws the window away: the run is ending anyway
            out = merge_windows(windows)
        self._window_n += 1
        if self._windows:
            # The round trip is what the call cost beyond the recording: a device that records a tenth of a
            # second and answers in a tenth of a second is not slow, and one that answers in half a second
            # is. Negative is impossible and is reported as nothing rather than as a negative number.
            spent = (time.perf_counter() - started) * 1000.0
            self.emit("window", n=self._window_n, start_s=round(out.start_s, 6), end_s=round(out.end_s, 6),
                      counts=[int(c) for c in out.counts], spikes=int(sum(int(c) for c in out.counts)),
                      round_trip_ms=round(max(spent - duration_s * 1000.0, 0.0), 3),
                      stimulated=self._stims > self._stims_said)
            self._stims_said = self._stims
        return out

    def emit(self, kind: str, **data) -> None:
        event = {"kind": kind, "t_s": round(self._device.now(), 6), **data}
        self.events.append(event)
        if self._on_event is not None:
            self._on_event(event)

    def progress(self, done: int, total: int, phase: str = "trials") -> None:
        self.emit("progress", phase=phase, done=done, total=total)


class Template(Generic[C]):
    id: ClassVar[str]
    version: ClassVar[str] = "1.0.0"
    title: ClassVar[str] = ""          # short human name for catalogs
    Config: ClassVar[type[TemplateConfig]]
    envelope: ClassVar[Envelope] = Envelope()
    stimulates: ClassVar[bool] = True   # False for recording-only templates
    windows: ClassVar[bool] = True
    """Whether each observation is reported as it happens.

    A run of an experiment has tens of windows and a screen draws them as they arrive. A check takes
    hundreds of one-millisecond observations to measure the round trip, which are a measurement and not a
    recording of the culture, so it says no here and reports its own summary instead."""
    channel_roles: ClassVar[dict[str, str]] = {}
    """What each channel parameter is for: "stim" where pulses go, "observe" where spikes are counted.

    A film names holes rather than numbers, and a hole says what it is for, so something has to know which
    parameter listens and which one stimulates. The schema cannot: both are lists of integers. A template
    says it here, and a film whose observation hole was dropped into the stimulated parameter is refused
    instead of quietly stimulating where the plan said to listen."""

    @classmethod
    def decides_every_ms(cls, config: TemplateConfig) -> float | None:
        """How long one turn of this template's loop has, or None for a template that does not close one.

        A closed loop is the only thing that cares how fast a device answers: it stimulates on what it just
        observed, so a device slower than this interval is running a different experiment from the one that
        was written. A lab server reads this to decide which validation records are good enough for a run.
        """
        return None

    def plan(self, config: TemplateConfig) -> list | None:
        """Optional: the stimulation schedule [(t_s, channels, Pulse), ...] this config will deliver,
        so the gateway can reject an unsafe job before it is queued. None = cannot be known ahead."""
        return None

    def run(self, ctx: RunContext) -> dict:
        """Implement the experiment. Return a JSON-serialisable summary."""
        raise NotImplementedError

    @classmethod
    def schema(cls) -> dict:
        return {"id": cls.id, "version": cls.version, "params": cls.Config.model_json_schema(),
                "envelope": cls.envelope.to_dict()}

    @classmethod
    def info(cls) -> dict:
        """Catalog entry: what it does, how long a default run takes, what it needs."""
        doc = (cls.__doc__ or "").strip().splitlines()
        props = cls.Config.model_json_schema().get("properties", {})
        key = "channels" if "channels" in props else "input_channels" if "input_channels" in props else None
        ch = props.get(key, {}) if key else {}
        try:
            default_cfg = cls.Config()
            est = default_cfg.estimate_duration_s()
        except Exception:
            est = None
        # Every channel parameter, not just the first: a film fills them all, and a console cannot draw a
        # hole for a parameter it was never told about. `channels` stays as it was for 1.0 readers.
        params = []
        for name, spec in props.items():
            shape = spec if spec.get("type") == "array" else next(
                (a for a in spec.get("anyOf", []) if a.get("type") == "array"), None)
            one = (spec.get("type") == "integer") or any(a.get("type") == "integer" for a in spec.get("anyOf", []))
            if name not in cls.channel_roles and not (name.endswith("channels") or name == "channel"):
                continue
            params.append({"param": name, "role": cls.channel_roles.get(name, "stim"),
                           "min": (shape or {}).get("minItems", 1 if one else None),
                           "max": (shape or {}).get("maxItems", 1 if one else None)})
        return {"id": cls.id, "version": cls.version, "title": cls.title or cls.id,
                "description": doc[0] if doc else "", "stimulates": cls.stimulates,
                "estimated_duration_s": est,
                "channels": {"param": key, "min": ch.get("minItems"), "max": ch.get("maxItems")} if ch else None,
                "channel_params": params or None}


def firing_stats(window: SpikeWindow) -> dict:
    dur = max(window.end_s - window.start_s, 1e-9)
    rates = window.counts / dur
    return {"duration_s": round(dur, 3), "mean_rate_hz": round(float(np.mean(rates)), 4),
            "active_channels": int(np.sum(rates >= 0.1)), "per_channel_hz": [round(float(r), 3) for r in rates]}
