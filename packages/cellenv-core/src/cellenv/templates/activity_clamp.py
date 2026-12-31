from typing import Annotated, ClassVar

import numpy as np
from pydantic import Field, model_validator

from ..envelope import Envelope, Pulse
from ..template import Template, TemplateConfig


class ActivityClampConfig(TemplateConfig):
    """Every window, count the spikes on the sense channels. If the count was below target_spikes, stimulate the
    stimulation channels at the start of the next window (at most max_pulses in the run)."""
    channels: Annotated[list[int], Field(min_length=1, max_length=8, description="Stimulation channels")]
    sense_channels: Annotated[list[int], Field(min_length=1, max_length=16, description="Channels whose spikes are counted")]
    target_spikes: Annotated[int, Field(ge=1, le=500, description="Spikes per window on the sense channels to hold")] = 3
    window_ms: Annotated[int, Field(ge=50, le=1000, description="Control period; also the shortest gap between pulses")] = 100
    duration_s: Annotated[float, Field(ge=1, le=600, description="Length of the closed-loop phase")] = 30.0
    max_pulses: Annotated[int, Field(ge=1, le=2000, description="Upper bound on pulses in the run")] = 200
    width_us: Annotated[int, Field(ge=20, le=400, multiple_of=20)] = 200
    amplitude_ua: Annotated[float, Field(gt=0, le=3.0)] = 1.0

    @model_validator(mode="after")
    def _windows(self):
        if self.windows() < 2:
            raise ValueError("duration_s must hold at least two windows")
        return self

    def windows(self) -> int:
        return int(self.duration_s * 1000 // self.window_ms)

    def estimate_duration_s(self) -> float:
        return 2 * self.baseline_s + self.windows() * self.window_ms / 1000


class ActivityClamp(Template[ActivityClampConfig]):
    """Closed loop: stimulate whenever activity on the sense channels drops below a target, to hold it there."""
    id = "activity_clamp"
    channel_roles: ClassVar[dict[str, str]] = {"channels": "stim", "sense_channels": "observe"}
    title = "Activity clamp"
    Config = ActivityClampConfig
    envelope = Envelope(max_amplitude_ua=3.0, max_width_us=400, max_charge_per_run_nc=5_000.0)

    @classmethod
    def decides_every_ms(cls, config) -> float:
        return float(config.window_ms)

    def plan(self, cfg):
        # The loop decides at run time which windows get a pulse, so preflight checks the worst case: a pulse at the
        # start of every window after the first, up to max_pulses. What runs is always a subset of this schedule.
        win = cfg.window_ms / 1000
        n = min(cfg.max_pulses, cfg.windows() - 1)
        return [((i + 1) * win, list(cfg.channels), Pulse(cfg.width_us, cfg.amplitude_ua)) for i in range(n)]

    def run(self, ctx):
        cfg = ctx.config
        pulse = Pulse(cfg.width_us, cfg.amplitude_ua)
        win = cfg.window_ms / 1000
        sense = list(cfg.sense_channels)
        n = cfg.windows()
        every = max(1, n // 100)
        counts, fired = [], []
        delivered, last = 0, None
        for i in range(n):
            fire = last is not None and last < cfg.target_spikes and delivered < cfg.max_pulses
            if fire:
                ctx.stim(cfg.channels, pulse)
                delivered += 1
            w = ctx.observe(win)
            last = int(w.counts[sense].sum())
            counts.append(last)
            fired.append(fire)
            if (i + 1) % every == 0 or i + 1 == n:
                ctx.emit("trial", i=i, spikes=last, pulses=delivered)
                ctx.progress(i + 1, n)
        c, f = np.array(counts), np.array(fired)
        on, off = c[f], c[~f]
        return {"windows": n, "pulses": delivered, "pulse_fraction": round(float(f.mean()), 3),
                "target_spikes": cfg.target_spikes,
                "mean_sense_spikes_per_window": round(float(c.mean()), 3),
                "at_or_above_target": round(float((c >= cfg.target_spikes).mean()), 3),
                "mean_spikes_with_pulse": round(float(on.mean()), 3) if on.size else None,
                "mean_spikes_without_pulse": round(float(off.mean()), 3) if off.size else None,
                "max_pulses_reached": delivered >= cfg.max_pulses}
