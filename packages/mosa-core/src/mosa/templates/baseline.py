from pydantic import Field
from ..template import Template, TemplateConfig, firing_stats


class BaselineConfig(TemplateConfig):
    duration_s: float = Field(60.0, gt=0, le=3600)
    baseline_s: float = 0.0

    def estimate_duration_s(self) -> float:
        return self.duration_s


class Baseline(Template[BaselineConfig]):
    """Record spontaneous activity without stimulation."""
    id = "baseline"
    Config = BaselineConfig

    def run(self, ctx):
        return firing_stats(ctx.observe(ctx.config.duration_s))
