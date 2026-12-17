"""Templates: declarative, versioned experiments that run on any backend."""
from __future__ import annotations
from typing import ClassVar, Generic, TypeVar
import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from .device import Device, SpikeWindow
from .envelope import Envelope, Guard, Pulse


class TemplateConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    baseline_s: float = Field(10.0, ge=0, le=600, description="Spontaneous activity recorded before and after the run")
    record: bool = Field(False, description="Save a spike/stim recording file")

    def estimate_duration_s(self) -> float:
        return 2 * self.baseline_s


C = TypeVar("C", bound=TemplateConfig)


class RunContext:
    """What a template sees while running: guarded stimulation, observation and event output."""

    def __init__(self, device: Device, config: TemplateConfig, guard: Guard):
        self.device, self.config = device, config
        self.ledger = guard
        self.events: list[dict] = []

    def stim(self, channels: list[int], pulse: Pulse) -> float:
        self.ledger.admit(self.device.now(), list(channels), pulse)   # raises before the device is touched
        return self.device.stim(list(channels), pulse)

    def observe(self, duration_s: float) -> SpikeWindow:
        return self.device.observe(duration_s)

    def emit(self, kind: str, **data) -> None:
        self.events.append({"kind": kind, "t_s": round(self.device.now(), 6), **data})


class Template(Generic[C]):
    id: ClassVar[str]
    version: ClassVar[str] = "1.0.0"
    Config: ClassVar[type[TemplateConfig]]
    envelope: ClassVar[Envelope] = Envelope()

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


def firing_stats(window: SpikeWindow) -> dict:
    dur = max(window.end_s - window.start_s, 1e-9)
    rates = window.counts / dur
    return {"duration_s": round(dur, 3), "mean_rate_hz": round(float(np.mean(rates)), 4),
            "active_channels": int(np.sum(rates >= 0.1)), "per_channel_hz": [round(float(r), 3) for r in rates]}
