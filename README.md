# Cellenv

**Write a cultured-neuron experiment once, run it on a simulator or on real hardware, and never let a pulse
exceed the safety limits in force.**

[한국어](README.ko.md) · [Getting started](docs/getting-started.md) · [Concepts](docs/concepts.md) ·
[CLI](docs/cli.md) · [Examples](examples/) · [Roadmap](ROADMAP.md)

Cellenv is an open-source SDK and lab server for experiments on living neural cultures grown on
multi-electrode arrays (organoid intelligence, biocomputing, in-vitro electrophysiology):

- **Templates.** An experiment is a versioned Python class with a typed parameter model. The same template
  runs on the built-in simulator, on Cortical Labs' CL1 through an adapter, or on any device with a backend.
- **Safety envelope.** Lab, project and template policies stack (the strictest limit wins) and narrow as a
  culture's health score drops. Every pulse is checked twice: when the job is submitted and again just before
  the device is touched. Denials carry a reason code.
- **Provenance.** Each run writes a result package with a manifest, the parameters, the policy digest and a
  hash-chained audit log of every admitted and denied pulse.
- **Lab server and console.** `cellenv-server` queues jobs across devices and people, with roles, policy
  approvals and a web console. Device agents connect out to it, so devices need no open ports.

> **Not a medical device.** Cellenv does not replace your institution's ethics approval, the hardware
> vendor's own limits, or a researcher's judgement. The policy numbers in `examples/` are format examples,
> not validated safety limits.

## Quickstart (simulator, about a minute)

```bash
pip install cellenv          # Python 3.11+
cellenv doctor               # checks Python, the simulator and installed templates
cellenv templates
cellenv run stim_response -P 'channels=[27,28]' -P trials=20 --seed 1
cellenv show <job id printed above>    # result, safety summary, audit chain
```

Quote values with brackets (`'channels=[27,28]'`) so your shell passes them through. `-P key=value` reads
`value` as JSON when it can; `-p '{"channels": [27, 28]}'` or `-p @params.json` take a whole object.

Now try a lab policy that blocks channel 0, and watch the job get rejected before anything runs:

```bash
curl -O https://raw.githubusercontent.com/SVAbel/cellenv/main/examples/policies/lab-policy.example.json
cellenv run stim_response -P 'channels=[0,1]' --policy lab-policy.example.json
# rejected before running: SAFETY_ENVELOPE: CHANNELS: ... channels blocked by policy ...: [0]
```

## From Python

```python
from cellenv import LocalRunner, load_backend
from cellenv.templates import get

runner = LocalRunner(load_backend("sim"), out_root="cellenv-runs", device_options={"seed": 1})
job = runner.submit(get("stim_response"), channels=[27, 28], trials=10)   # QUEUED, or REJECTED with a reason
job = runner.run_all()[0]
print(job.state, job.summary["response_probability"], job.output_dir)
```

Your own experiment is a small class. See [Writing templates](docs/writing-templates.md) and
[examples/02_custom_template.py](examples/02_custom_template.py):

```python
from cellenv import Pulse, Template, TemplateConfig

class Config(TemplateConfig):
    channels: list[int]
    pulses: int = 10

class Burst(Template[Config]):
    """Stimulate, then count the spikes in the next 50 ms."""
    id = "burst"
    Config = Config

    def run(self, ctx):
        counts = []
        for _ in range(ctx.config.pulses):
            ctx.stim(ctx.config.channels, Pulse(width_us=200, amplitude_ua=1.0))   # checked by the envelope
            counts.append(int(ctx.observe(0.05).counts.sum()))
            ctx.observe(0.5)
        return {"spikes": counts}
```

```bash
cellenv run burst -t burst.py -P 'channels=[5]'
```

## Lab server and console

```bash
pip install cellenv-server
cellenv-server                               # API and console on http://127.0.0.1:8700, simulator sim-01 included
cellenv login http://127.0.0.1:8700
cellenv check stim_response -P 'channels=[27,28]' -P amplitude_ua=3    # every check, the layer behind it, and a fix
cellenv submit stim_response -P 'channels=[27,28]' --device sim-01 --wait
```

Containers, configuration, backups, upgrades and security: [docs/ops/operations.md](docs/ops/operations.md)
(Korean for now). The console UI is in Korean in v0.1; English is planned for v0.2.

## Packages

| Package | What it is | Depends on |
| --- | --- | --- |
| [`cellenv-envelope`](packages/cellenv-envelope) | Policies, per-pulse guard, cumulative budgets, hash-chained audit log | Standard library only |
| [`cellenv`](packages/cellenv-core) | Templates, simulator, runner, result format, `Client`, `cellenv` CLI | cellenv-envelope, pydantic, numpy |
| [`cellenv-protocol`](packages/cellenv-protocol) | Agent protocol v1 and the device-agent runtime (`cellenv-agent`) | cellenv, websockets |
| [`cellenv-server`](services/server) | Lab server: queue, devices, cultures, users, policies, console | cellenv, cellenv-protocol, FastAPI |
| [`cellenv-cl`](agents/cellenv-agent-cl) | Adapter for Cortical Labs' `cl` API (CL1 or its simulator) | cellenv, cellenv-protocol |

The contracts (job, policy and result JSON Schemas, agent messages) live in [proto/v1](proto/v1) and are
generated from the code. Layout and design: [docs/architecture.md](docs/architecture.md).

## Develop

```bash
git clone https://github.com/SVAbel/cellenv && cd cellenv
make setup        # uv + npm
make verify       # lint, tests, examples, license boundary, proto, end to end
make dist-smoke   # build wheels, install them in a fresh venv, run the quickstart and examples
```

See [CONTRIBUTING.md](CONTRIBUTING.md) (DCO sign-off; safety changes need a failing test first) and
[SECURITY.md](SECURITY.md) (a way around a policy is a security issue).

## License

Apache-2.0. See [LICENSE](LICENSE), [NOTICE](NOTICE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
The name "Cellenv" is not licensed with the code: see [TRADEMARKS.md](TRADEMARKS.md).
Cortical Labs' `cl-sdk` is an optional install under its own license and is not redistributed here.
If you use Cellenv in research, please cite it ([CITATION.cff](CITATION.cff)).
