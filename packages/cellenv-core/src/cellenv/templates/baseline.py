import numpy as np
from pydantic import Field

from ..device import SpikeWindow
from ..template import Template, TemplateConfig, firing_stats


class BaselineConfig(TemplateConfig):
    duration_s: float = Field(60.0, gt=0, le=3600)
    baseline_s: float = 0.0

    def estimate_duration_s(self) -> float:
        return self.duration_s


class Baseline(Template[BaselineConfig]):
    """Record spontaneous activity without stimulation."""
    id = "baseline"
    title = "Spontaneous baseline"
    Config = BaselineConfig
    stimulates = False

    def run(self, ctx):
        # Observe in 1 s slices so progress streams and a cancel takes effect within a second.
        total = ctx.config.duration_s
        n = max(1, int(np.ceil(total)))
        windows = []
        for i in range(n):
            windows.append(ctx.observe(min(1.0, total - i)))
            ctx.progress(i + 1, n, phase="recording")
        merged = SpikeWindow(windows[0].start_s, windows[-1].end_s,
                             np.sum([w.counts for w in windows], axis=0),
                             [e for w in windows for e in w.events])
        return firing_stats(merged)
