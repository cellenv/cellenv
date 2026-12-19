"""Write your own experiment as a Template and run it on the simulator.

    python examples/02_custom_template.py
    cellenv run paired_pulse -t examples/02_custom_template.py -P 'channels=[10]'

A template is a parameter model (pydantic) plus a `run` method. Every `ctx.stim` passes through the
safety envelope before it reaches the device, so a template cannot exceed the limits in force.
`plan` is optional; when given, an unsafe job is rejected before it is queued.
To ship templates as a package, add an entry point:

    [project.entry-points."cellenv.templates"]
    paired_pulse = "my_lab.templates:PairedPulse"
"""
from typing import Annotated

import numpy as np
from pydantic import Field

from cellenv import Envelope, LocalRunner, Pulse, Template, TemplateConfig, load_backend


class PairedPulseConfig(TemplateConfig):
    channels: Annotated[list[int], Field(min_length=1, max_length=4)]
    gap_ms: Annotated[int, Field(ge=20, le=500)] = 50          # time between the two pulses
    amplitude_ua: Annotated[float, Field(gt=0, le=2.0)] = 1.0
    pairs: Annotated[int, Field(ge=1, le=100)] = 10
    window_ms: Annotated[int, Field(ge=10, le=200)] = 40
    baseline_s: float = 1.0

    def estimate_duration_s(self) -> float:
        return 2 * self.baseline_s + self.pairs * 1.0


class PairedPulse(Template[PairedPulseConfig]):
    """Two pulses a short gap apart; compare the response to the second with the first."""
    id = "paired_pulse"
    version = "0.1.0"
    title = "Paired-pulse ratio"
    Config = PairedPulseConfig
    envelope = Envelope(id="paired_pulse", max_amplitude_ua=2.0, max_charge_per_run_nc=1_000.0)

    def plan(self, cfg):
        pulse = Pulse(200, cfg.amplitude_ua)
        steps = []
        for i in range(cfg.pairs):
            t = i * 1.0
            steps += [(t, list(cfg.channels), pulse), (t + cfg.gap_ms / 1000, list(cfg.channels), pulse)]
        return steps

    def run(self, ctx):
        cfg = ctx.config
        pulse = Pulse(200, cfg.amplitude_ua)
        first, second = [], []
        for i in range(cfg.pairs):
            ctx.stim(cfg.channels, pulse)
            first.append(ctx.observe(cfg.window_ms / 1000).counts.sum())
            ctx.observe(max(cfg.gap_ms - cfg.window_ms, 0) / 1000)
            ctx.stim(cfg.channels, pulse)
            second.append(ctx.observe(cfg.window_ms / 1000).counts.sum())
            ctx.progress(i + 1, cfg.pairs)
            ctx.observe(0.8)
        ratio = float(np.mean(second) / max(np.mean(first), 1e-9))
        return {"pairs": cfg.pairs, "mean_first": float(np.mean(first)), "mean_second": float(np.mean(second)),
                "paired_pulse_ratio": round(ratio, 3)}


if __name__ == "__main__":
    import tempfile

    runner = LocalRunner(load_backend("sim"), tempfile.mkdtemp(prefix="cellenv-pp-"), device_options={"seed": 2})
    job = runner.submit(PairedPulse, channels=[10, 11], pairs=5, gap_ms=60)
    job = runner.run_all()[0]
    print(job.state.value, job.summary)
    assert job.state.value == "COMPLETED"

    # A lab policy that blocks channel 10: `plan` lets the runner reject the job before anything runs.
    strict = LocalRunner(load_backend("sim"), tempfile.mkdtemp(prefix="cellenv-pp-"),
                         policy=Envelope(id="lab", blocked_channels=frozenset({10})))
    rejected = strict.submit(PairedPulse, channels=[10, 11])
    print(rejected.state.value, rejected.error)
    assert rejected.state.value == "REJECTED" and "CHANNELS" in rejected.error
