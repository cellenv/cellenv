from typing import Annotated, ClassVar

import numpy as np
from pydantic import Field

from ..envelope import Envelope, Pulse
from ..template import Template, TemplateConfig


class StimResponseConfig(TemplateConfig):
    channels: Annotated[list[int], Field(min_length=1, max_length=8)]
    width_us: Annotated[int, Field(ge=20, le=400, multiple_of=20)] = 200
    amplitude_ua: Annotated[float, Field(gt=0, le=3.0)] = 1.5
    trials: Annotated[int, Field(ge=1, le=500)] = 50
    iti_s: Annotated[float, Field(ge=0.2, le=10)] = 1.0
    window_ms: Annotated[int, Field(ge=10, le=500)] = 100

    def estimate_duration_s(self) -> float:
        return 2 * self.baseline_s + self.trials * self.iti_s


class StimResponse(Template[StimResponseConfig]):
    """Stimulate the same channels repeatedly and count spikes in a window after each pulse."""
    id = "stim_response"
    channel_roles: ClassVar[dict[str, str]] = {"channels": "stim"}
    title = "Stimulus response"
    Config = StimResponseConfig
    envelope = Envelope(max_amplitude_ua=3.0, max_width_us=400, max_charge_per_run_nc=5_000.0)

    def plan(self, cfg):
        # stimulus times relative to the start of the run; spacing is what the rate limit checks
        return [(i * max(cfg.iti_s, cfg.window_ms / 1000), list(cfg.channels), Pulse(cfg.width_us, cfg.amplitude_ua))
                for i in range(cfg.trials)]

    def run(self, ctx):
        cfg = ctx.config
        pulse = Pulse(cfg.width_us, cfg.amplitude_ua)
        win_s = cfg.window_ms / 1000
        evoked = []
        for i in range(cfg.trials):
            ctx.stim(cfg.channels, pulse)
            w = ctx.observe(win_s)
            evoked.append(w.counts)
            ctx.emit("trial", i=i, spikes=int(w.counts.sum()), counts=[int(x) for x in w.counts])
            ctx.progress(i + 1, cfg.trials)
            if cfg.iti_s > win_s:
                ctx.observe(cfg.iti_s - win_s)
        ev = np.array(evoked)
        per_ch = ev.mean(axis=0)
        return {"trials": cfg.trials, "mean_evoked_spikes_per_trial": round(float(ev.sum(axis=1).mean()), 3),
                "response_probability": round(float((ev.sum(axis=1) > 0).mean()), 3),
                # stable, so that channels with the same mean come out in the same order on every machine
                "top_channels": [int(c) for c in np.argsort(-per_ch, kind="stable")[:5]],
                "mean_per_channel": [round(float(x), 3) for x in per_ch]}
