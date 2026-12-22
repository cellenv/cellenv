# Writing templates

A template is a Python class. The quickest start is a scaffold that already runs:

```bash
cellenv init template burst-protocol
cd burst-protocol && pip install -e . && pytest     # two tests pass before you change anything
cellenv run burst_protocol -P 'channels=[27]'
```

It writes the package, the entry point, a template with every `TODO` marked, and tests for a completed run and
for a job the lab policy rejects. A single file works too:
[examples/02_custom_template.py](https://github.com/cellenv/cellenv/blob/main/examples/02_custom_template.py). This page explains each part.

```python
from typing import Annotated
from pydantic import Field
from cellenv import Envelope, Pulse, Template, TemplateConfig

class PairedPulseConfig(TemplateConfig):
    channels: Annotated[list[int], Field(min_length=1, max_length=4)]
    gap_ms: Annotated[int, Field(ge=20, le=500)] = 50
    amplitude_ua: Annotated[float, Field(gt=0, le=2.0)] = 1.0
    pairs: Annotated[int, Field(ge=1, le=100)] = 10

class PairedPulse(Template[PairedPulseConfig]):
    """Two pulses a short gap apart; compare the response to the second with the first."""
    id = "paired_pulse"
    version = "0.1.0"
    title = "Paired-pulse ratio"
    Config = PairedPulseConfig
    envelope = Envelope(id="paired_pulse", max_amplitude_ua=2.0, max_charge_per_run_nc=1_000.0)

    def plan(self, cfg): ...
    def run(self, ctx): ...
```

## Identity

- `id`: unique, lowercase with underscores. It is what users type and what results record.
- `version`: SemVer. Bump it when the behaviour or the result format changes; results store it.
- `title` and the first line of the docstring appear in `cellenv templates` and the console catalog.
- `stimulates = False` for recording-only templates.

## Parameters

`Config` subclasses `TemplateConfig`, a frozen pydantic model that forbids unknown fields. It already has
`baseline_s` (spontaneous activity recorded before and after, default 10 s) and `record` (save a raw
recording). Put limits on every field (`Field(ge=..., le=...)`): they are the first check, they become the
JSON Schema in `cellenv schema` and `proto/v1/templates/`, and the console builds its form from them.
Override `estimate_duration_s()` so queues and leases know how long a run takes.

## The template's envelope

`envelope` is a policy that always applies to this template, intersected with the lab's. Use it for limits
that belong to the protocol itself. It can only narrow what the lab allows, never widen it.

## plan (optional, recommended)

`plan(cfg)` returns the stimulation schedule a config will deliver, as `[(t_s, channels, Pulse), ...]` with
times from the start of the run. The guard dry-runs it at submit, so a job that would break a rate limit or a
budget is rejected before it is queued, with the step that failed.

### Closed loop

When the schedule depends on what the culture does, return the **worst case**: every pulse the loop could
deliver, at the earliest times it could deliver them. Preflight then rejects a job whose worst case breaks a
limit, and what runs is always a subset of what was checked. The built-in
[`activity_clamp`](https://github.com/cellenv/cellenv/blob/main/packages/cellenv-core/src/cellenv/templates/activity_clamp.py) does this: it may pulse at
the start of any window, up to `max_pulses`, so its plan is exactly that. Returning `None` skips the dry run;
only the per-pulse check is left, and a job can then fail halfway through, so avoid it.

```bash
cellenv run activity_clamp -P 'channels=[27]' -P 'sense_channels=[26,28,19,35]' -P target_spikes=4 -P duration_s=10
```

## run

```python
def run(self, ctx):
    cfg = ctx.config
    for i in range(cfg.pairs):
        ctx.stim(cfg.channels, Pulse(200, cfg.amplitude_ua))
        w = ctx.observe(cfg.window_ms / 1000)
        ctx.emit("trial", i=i, spikes=int(w.counts.sum()))
        ctx.progress(i + 1, cfg.pairs)
    return {"pairs": cfg.pairs}
```

- Only use `ctx`: `stim`, `observe`, `emit`, `progress`, `config`. `ctx.device` is the same guarded
  path with the rest of the `Device` interface; a backend's own extra methods are not reachable from it.
- `observe` advances time. Wait with `ctx.observe(seconds)`, not `time.sleep`.
- A cancel or an expired lease takes effect at the next `stim` or `observe`. Keep each `observe` short
  (about a second) in long recordings so a cancel is prompt.
- A device agent runs your template in [a process of its own](safety-envelope.md#templates-in-a-process-of-their-own).
  Nothing changes if you keep to `ctx`: there is no `ctx.ledger`, and `print` goes to the agent's error output.
  Try it with `cellenv run --isolate`. The class must be in a module or a file, not inside a function.
- Return a small JSON-serialisable summary. Large data goes into events or the recording.

## Test it

```python
from cellenv import LocalRunner, load_backend

def test_paired_pulse(tmp_path):
    r = LocalRunner(load_backend("sim"), str(tmp_path), device_options={"seed": 1})
    job = r.submit(PairedPulse, channels=[10], pairs=3)
    assert r.run_all()[0].state.value == "COMPLETED"
```

## Share it

From a file: `cellenv run paired_pulse -t paired_pulse.py`, or `cellenv.templates.load_template_file(path)`.

As a package, so `cellenv`, the lab server and device agents all see it once installed:

```toml
[project.entry-points."cellenv.templates"]
paired_pulse = "my_lab.templates:PairedPulse"
```

A template must be installed on the server (for preflight) and on the device agent (to run). A broken plugin
is skipped with a warning and never hides the built-in templates.
