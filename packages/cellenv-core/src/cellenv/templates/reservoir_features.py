from typing import Annotated, ClassVar, Literal

import numpy as np
from pydantic import Field, model_validator

from ..envelope import Envelope, Pulse
from ..template import Template, TemplateConfig


class ReservoirFeaturesConfig(TemplateConfig):
    """Each input is a vector of values in [0, 1], one per input channel.

    spatial: an input channel is stimulated once if its value >= threshold.
    rate:    an input channel gets round(value * max_pulses) pulses spread over the stimulus window."""
    inputs: Annotated[list[list[float]], Field(min_length=1, max_length=1000)]
    input_channels: Annotated[list[int], Field(min_length=1, max_length=8)]
    encoding: Literal["spatial", "rate"] = "spatial"
    threshold: Annotated[float, Field(ge=0, le=1)] = 0.5
    max_pulses: Annotated[int, Field(ge=1, le=5)] = 3
    width_us: Annotated[int, Field(ge=20, le=400, multiple_of=20)] = 200
    amplitude_ua: Annotated[float, Field(gt=0, le=3.0)] = 1.5
    stim_window_ms: Annotated[int, Field(ge=50, le=500)] = 200
    window_ms: Annotated[int, Field(ge=20, le=1000)] = 300
    bins: Annotated[int, Field(ge=1, le=20)] = 3
    rest_ms: Annotated[int, Field(ge=0, le=2000)] = 100

    @model_validator(mode="after")
    def _shape(self):
        n = len(self.input_channels)
        for i, v in enumerate(self.inputs):
            if len(v) != n:
                raise ValueError(f"inputs[{i}] has {len(v)} values, expected {n} (one per input channel)")
            if any(not 0 <= x <= 1 for x in v):
                raise ValueError(f"inputs[{i}] values must be in [0, 1]")
        return self

    def estimate_duration_s(self) -> float:
        per = (self.stim_window_ms + self.window_ms + self.rest_ms) / 1000
        return 2 * self.baseline_s + len(self.inputs) * per


class ReservoirFeatures(Template[ReservoirFeaturesConfig]):
    """Encode input vectors as stimulation patterns and record a channel x time-bin feature matrix per input."""
    id = "reservoir_features"
    channel_roles: ClassVar[dict[str, str]] = {"input_channels": "stim"}
    title = "Reservoir features"
    Config = ReservoirFeaturesConfig
    envelope = Envelope(max_amplitude_ua=3.0, max_width_us=400, max_charge_per_run_nc=20_000.0)

    @staticmethod
    def _pattern(cfg, vec) -> list[tuple[float, list[int]]]:
        """(offset_s within the stimulus window, channels) for one input."""
        if cfg.encoding == "spatial":
            on = [c for c, x in zip(cfg.input_channels, vec, strict=False) if x >= cfg.threshold]
            return [(0.0, on)] if on else []
        slots = cfg.max_pulses
        step = cfg.stim_window_ms / 1000 / slots
        out = []
        for k in range(slots):
            on = [c for c, x in zip(cfg.input_channels, vec, strict=False) if round(x * cfg.max_pulses) > k]
            if on:
                out.append((k * step, on))
        return out

    def plan(self, cfg):
        pulse = Pulse(cfg.width_us, cfg.amplitude_ua)
        per = (cfg.stim_window_ms + cfg.window_ms + cfg.rest_ms) / 1000
        return [(i * per + off, ch, pulse) for i, vec in enumerate(cfg.inputs) for off, ch in self._pattern(cfg, vec)]

    def run(self, ctx):
        cfg = ctx.config
        pulse = Pulse(cfg.width_us, cfg.amplitude_ua)
        bin_s = cfg.window_ms / 1000 / cfg.bins
        features = []
        n = len(cfg.inputs)
        for i, vec in enumerate(cfg.inputs):
            t = 0.0
            for off, ch in self._pattern(cfg, vec):
                if off > t:
                    ctx.observe(off - t)
                    t = off
                ctx.stim(ch, pulse)
            if cfg.stim_window_ms / 1000 > t:
                ctx.observe(cfg.stim_window_ms / 1000 - t)
            bins = [ctx.observe(bin_s).counts for _ in range(cfg.bins)]
            features.append(np.stack(bins, axis=1))            # (channels, bins)
            if cfg.rest_ms:
                ctx.observe(cfg.rest_ms / 1000)
            ctx.progress(i + 1, n, phase="inputs")
        f = np.array(features)                                   # (inputs, channels, bins)
        flat = f.reshape(n, -1)
        spread = float(np.mean(np.std(flat, axis=0))) if n > 1 else 0.0
        return {"inputs": n, "feature_shape": list(f.shape[1:]),
                "mean_spikes_per_input": round(float(flat.sum(axis=1).mean()), 3),
                "feature_spread": round(spread, 4),
                "mean_per_channel": [round(float(x), 3) for x in f.sum(axis=2).mean(axis=0)],
                "features": f.astype(int).tolist()}
