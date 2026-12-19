"""Backend interface. Hardware vendors plug in by implementing Backend and Device."""
from __future__ import annotations

from dataclasses import dataclass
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


@runtime_checkable
class Backend(Protocol):
    name: str
    def open(self, **options) -> Device: ...
