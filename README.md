<p align="center">
  <img src="docs/assets/logo.png" alt="Cellenv logo: an electrode grid in a culture dish inside a protective ring" width="120">
</p>

<h1 align="center">Cellenv</h1>

<p align="center"><i>Write a cultured-neuron experiment once, run it on a simulator or on real hardware,<br>and never let a pulse exceed the safety limits in force.</i></p>

<p align="center"><b>English</b> | <a href="README.ko.md">한국어</a></p>

<p align="center">
  <a href="https://github.com/cellenv/cellenv/actions/workflows/core-ci.yml"><img src="https://github.com/cellenv/cellenv/actions/workflows/core-ci.yml/badge.svg" alt="CI"></a>
  <a href="https://pypi.org/project/cellenv/"><img src="https://img.shields.io/pypi/v/cellenv.svg" alt="PyPI"></a>
  <a href="https://pypi.org/project/cellenv/"><img src="https://img.shields.io/pypi/pyversions/cellenv.svg" alt="Python versions"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue.svg" alt="License: Apache-2.0"></a>
  <a href="https://doi.org/10.5281/zenodo.25771076"><img src="https://zenodo.org/badge/DOI/10.5281/zenodo.25771076.svg" alt="DOI: 10.5281/zenodo.25771076"></a>
  <a href="https://huggingface.co/spaces/cellenv/envelope-playground"><img src="https://img.shields.io/badge/%F0%9F%A4%97%20Space-envelope%20playground-yellow.svg" alt="Hugging Face Space"></a>
  <a href="https://huggingface.co/datasets/cellenv/sim-runs"><img src="https://img.shields.io/badge/%F0%9F%A4%97%20Dataset-sim--runs-yellow.svg" alt="Hugging Face dataset"></a>
</p>

<p align="center">
  <a href="https://cellenv.github.io/cellenv/">Documentation</a> ·
  <a href="docs/getting-started.md">Getting started</a> ·
  <a href="docs/concepts.md">Concepts</a> ·
  <a href="docs/cli.md">CLI</a> ·
  <a href="docs/safety-envelope.md">Safety envelope</a> ·
  <a href="examples/">Examples</a> ·
  <a href="ROADMAP.md">Roadmap</a>
</p>

Cellenv is an open-source SDK and lab server for experiments on living neural cultures grown on
multi-electrode arrays (organoid intelligence, biocomputing, in-vitro electrophysiology):

- **Templates.** An experiment is a versioned Python class with a typed parameter model. The same template
  runs on the built-in simulator and on any device with a backend, which is a few dozen lines
  (`cellenv init backend`). No vendor's code is in this repository and none is a dependency of it.
- **Safety envelope, as a published format.** Lab, project and template policies stack (the strictest limit
  wins) and narrow as a culture's health score drops. Every pulse is checked twice: when the job is submitted
  and again just before the device is touched. Denials carry a reason code.
  [`cellenv-envelope/1`](spec/cellenv-envelope-1/SPEC.md) is specified, not just shipped, with a
  [conformance suite](packages/cellenv-envelope/src/cellenv_envelope/conformance) of 54 cases, so the same envelope can be written
  in another language and checked: `cellenv-envelope conformance`.
- **Films, not channel numbers.** An experiment can say which electrodes it wants as a sheet of holes in
  micrometres rather than as channel numbers. The holes are laid on the array of the device the run is
  going to, each hole takes the electrode under it, and the distance is recorded. The same plan runs on an
  array numbered or spaced differently, and a preregistered study can fix the geometry instead of the
  numbering.
- **Provenance.** Each run writes a result package with a manifest, the parameters, the policy that
  applied, a hash-chained audit log of every admitted and denied pulse, and the software it was carried out
  under. `cellenv env --against <run>` says what has moved since, package by package.
- **Lab server and console.** `cellenv-server` queues jobs across devices and people, with roles, policy
  approvals and a web console that puts the next experiment on top of what the culture has already had. Device agents connect out to it, so devices need no open ports.

> **What this is, and what it is not.** Cellenv is an independently developed research and software project,
> validated on its simulator only: compatibility with physical hardware, accuracy, reliability and biological
> safety are not established. It is not for clinical use or for diagnosing, treating or preventing disease.
> The policy numbers in `examples/` are format examples, not validated safety limits, and the envelope does
> not replace your institution's ethics approval, the hardware vendor's own limits, or a researcher's
> judgement. Please read [DISCLAIMER.md](DISCLAIMER.md) before using this with hardware or biological
> material.

## Screenshots

Every image is real output. The terminal and playground images are regenerated with `scripts/docs/screenshots.py`,
the console images below with `scripts/docs/console_shots.mjs`.

| Run an experiment on the simulator | Rejected before anything runs |
|---|---|
| ![cellenv run stim_response prints the summary, then cellenv show lists the template, device, policy digest, charge and an intact audit chain](docs/assets/quickstart.png) | ![an out-of-range amplitude and an unknown parameter are refused with the field names, a blocked channel and a health-reduced amplitude limit are rejected with reason codes](docs/assets/safety.png) |
| **See templates and check your install** | **Try the envelope in your browser** |
| ![cellenv templates lists activity_clamp, baseline, reservoir_features, stim_response and validation, cellenv doctor checks Python, packages, backends and the simulator](docs/assets/templates.png) | [![the envelope playground on Hugging Face: three stacked policies, a plan, every check with the layer that set it, and the hash chain](docs/assets/playground.png)](https://huggingface.co/spaces/cellenv/envelope-playground)<br>[huggingface.co/spaces/cellenv/envelope-playground](https://huggingface.co/spaces/cellenv/envelope-playground): stack policies, plan a stimulation and tamper with the audit log, all in your browser |

## Quickstart (simulator, about a minute)

> **On PyPI from `v0.1.0`:** `cellenv-envelope`, `cellenv`, `cellenv-protocol` and `cellenv-server`.
> To work on Cellenv itself, use a checkout instead: `git clone https://github.com/cellenv/cellenv && cd
> cellenv && uv sync --all-packages`, and put `uv run` in front of the commands.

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
curl -O https://raw.githubusercontent.com/cellenv/cellenv/main/examples/policies/lab-policy.example.json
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

Your own experiment is a small class. `cellenv init template burst-protocol` writes a package that installs
and passes its tests before you change anything; see [Writing templates](docs/writing-templates.md) and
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
pip install cellenv-server                   # or `uv run cellenv-server` from a checkout
cellenv-server                               # API and console on http://127.0.0.1:8700, simulator sim-01 included
cellenv login http://127.0.0.1:8700
cellenv check stim_response -P 'channels=[27,28]' -P amplitude_ua=3    # every check, the layer behind it, and a fix
cellenv submit stim_response -P 'channels=[27,28]' --device sim-01 --wait
```

**The console is laid out as a lab.** The front page is a floor plan: the library where studies and terms
are registered, the prep room where a run is written, the safety gate it has to pass, the queue and the
incubator where it runs, and the archive it ends in. A run moves through the same five rooms on the
workbench, so what has happened and what is left are the same thing on both screens.

![the Cellenv console floor plan: the five rooms as a strip along the top with the run that ended last on it, and below it the prep room with its templates, the safety gate with the limits in force, the incubator with the culture and its devices, and the archive as a bar per run](docs/assets/console-plan.png)

**The workbench** is where an experiment is written, on top of the history of the culture it is for:

- **Culture timeline.** One column per day, as tall as that day's charge limit. The blocks are runs; hatched blocks
  were cut off; the orange one is the experiment you are writing. When the health score drops, so does the limit.
- **Values and allowed range.** Pulse width against amplitude. The blue area is what the device, lab, project and template
  limits, the health score and today's remaining charge leave open. Drag the point; if it leaves the area, the
  console names the limit it crossed and the nearest point that is allowed. Grey dots are earlier runs.
- **Safety panel.** The server's own answer: every check, the layer that set the limit, and a fix.
- **While it runs.** Each window is reported as it happens -- the spikes on every channel and how long the
  round trip took -- drawn against one clock, so a closed loop that is drifting is visible before it ends.

![the Cellenv workbench: nine days of a culture as columns with the runs in them and today's draft in orange, below it the allowed area of pulse width and amplitude with the point inside it, and the safety panel listing every check](docs/assets/console-workbench.png)

<sub>Simulator data: real runs on the built-in simulator, made with the clock set back day by day
(`scripts/docs/demo_lab.py`). No living culture was involved.</sub>

**A film** is how an experiment says which electrodes it wants without naming channel numbers. It is a sheet
of holes in micrometres -- what each one fills, whether it stimulates or listens, where it sits -- laid on
the array of the device the run is going to. The electrode under each hole is the channel, and the distance
between them is recorded. The same film runs on a device whose array is numbered differently, or spaced
differently, and it is the same experiment. A study registers a film instead of channel numbers, and a run
under it decides only where the film sits; moving or turning the whole film is not a deviation, moving one
hole is.

![the film board: an 8x8 array with four holes laid on it, two stimulating and two listening, the scale bar reading 250 µm at a 200 µm pitch, the controls that move and turn the film, and a table of the electrode each hole landed on with its distance](docs/assets/console-film.png)

**What a run did** is read in the same terms it was written in. A filmed run says which electrode each hole
sat on and how far off it was, beside the electrode the same hole sat on in the run before it: two runs of
one film land on different channels when the array is another one or the film was laid elsewhere, and both
are right. The combination is stated, and the holes that moved are named.

![the film record of a result: four holes with what they fill, what they are for, the channel this run and the channel last run, the combination they make, and a note naming the holes that sat on another electrode](docs/assets/console-film-result.png)

**Share or export** is how a run leaves the lab. It is told in sentences, and every number in them opens to the audit
entries it was counted from. Before the download, a check says which files and numbers hold up and what nobody has
stated yet, such as a licence. A run that does not match its own records is not exported. The download is an
[RO-Crate](https://www.researchobject.org/ro-crate/), which research data repositories read.

![the share page: the run in sentences with its numbers highlighted, the charge opened to the value stated, the value counted again and the audit entries behind it, and below it the checklist before export](docs/assets/console-share.png)

**Devices** is where a lab says what it has. A device is declared before it is run on: the array it is wired as, how
many channels, where its electrodes sit, and the calls its adapter offers. What the device itself reports is shown
beside the fields and never written into them, because a declaration filled in from the device would only compare
the device with itself. Each real device also carries the validation that stands for it, or says plainly that
experiments on it are refused.

![the devices page: the simulator with the validation that stands for it -- pass, how long ago, the round trip -- and a rig declared as mea-60 with 60 channels whose runs are refused because no validation stands](docs/assets/console-devices.png)

**A validation** is a run like any other, so what it found is read on its own result page: the verdict, and for each of
the six items what was measured and whether a failure refuses a run. Checking a device is itself an experiment on a
culture, so it is planned, limited and recorded like one.

![a validation record: pass, and the six items with what each measured -- the declared spec, film placement, three limits refused as asked, the round trip, the evoked response with its interval, and the activity before and after -- and which of them refuse a run](docs/assets/console-validation.png)

The console is in English and Korean (switch at the top right, or add `?lang=ko`).

Containers, configuration, backups, upgrades and security: [docs/ops/operations.md](docs/ops/operations.md)
(Korean for now).

## Packages

| Package | What it is | Depends on |
| --- | --- | --- |
| [`cellenv-envelope`](packages/cellenv-envelope) | Policies, per-pulse guard, cumulative budgets, hash-chained audit log | Standard library only |
| [`cellenv`](packages/cellenv-core) | Templates, simulator, runner, result format, `Client`, `cellenv` CLI | cellenv-envelope, pydantic, numpy |
| [`cellenv-protocol`](packages/cellenv-protocol) | Agent protocol v1 and the device-agent runtime (`cellenv-agent`) | cellenv, websockets |
| [`cellenv-server`](services/server) | Lab server: queue, devices, cultures, users, policies, console | cellenv, cellenv-protocol, FastAPI |

The contracts (job, policy and result JSON Schemas, agent messages) live in [proto/v1](proto/v1) and are
generated from the code. Layout and design: [docs/architecture.md](docs/architecture.md).

## Develop

```bash
git clone https://github.com/cellenv/cellenv && cd cellenv
make setup        # uv + npm
make verify       # lint, tests, examples, license boundary, proto, end to end
make dist-smoke   # build wheels, install them in a fresh venv, run the quickstart and examples
```

See [CONTRIBUTING.md](CONTRIBUTING.md) (DCO sign-off; safety changes need a failing test first) and
[SECURITY.md](SECURITY.md) (a way around a policy is a security issue).

## Data and demos

- [cellenv/sim-runs](https://huggingface.co/datasets/cellenv/sim-runs): 120 simulator runs and 2,160 trials of the
  built-in templates, regenerated deterministically by [hf/dataset/generate.py](hf/dataset/generate.py) (CC-BY-4.0).
- [cellenv/sim-evoked](https://huggingface.co/datasets/cellenv/sim-evoked): 7,680 single-pulse trials on 24 simulated
  cultures, split by culture for training a model (CC-BY-4.0), and
  [cellenv/sim-evoked-baseline](https://huggingface.co/cellenv/sim-evoked-baseline), the small model to beat on it.
- [cellenv/envelope-conformance](https://huggingface.co/datasets/cellenv/envelope-conformance): the
  `cellenv-envelope/1` conformance suite, one row per case.
- [cellenv/gateway-signing-conformance](https://huggingface.co/datasets/cellenv/gateway-signing-conformance): cases for
  signing and checking what a gateway tells a device to do, with a JavaScript implementation.
- [cellenv/envelope-playground](https://huggingface.co/spaces/cellenv/envelope-playground): the real
  `cellenv-envelope` wheel running in Pyodide.

## Project

[Governance](GOVERNANCE.md) · [Contributing](CONTRIBUTING.md) · [Code of Conduct](CODE_OF_CONDUCT.md) ·
[Security](SECURITY.md) · [Changelog](CHANGELOG.md) · [Roadmap](ROADMAP.md)

## License

Apache-2.0, "AS IS" and without warranties of any kind. See [LICENSE](LICENSE), [NOTICE](NOTICE),
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and [DISCLAIMER.md](DISCLAIMER.md).
The name "Cellenv" is not licensed with the code: see [TRADEMARKS.md](TRADEMARKS.md).
Device adapters are separate packages under their vendor's own terms; none is redistributed here
([docs/writing-backends.md](docs/writing-backends.md)).

### Credit and citation

If you pass on Cellenv or something built from its code, the licence asks you to keep the copyright notice and the text
of [NOTICE](NOTICE). Beyond that, credit is a request and not a condition: in research, please cite the version you ran
([CITATION.cff](CITATION.cff), or **Cite this repository** on GitHub; DOI [10.5281/zenodo.25771076](https://doi.org/10.5281/zenodo.25771076)), and in a product or a project, a line such as
"Built with Cellenv" is welcome. [ATTRIBUTION.md](ATTRIBUTION.md) has the wording for each case, and which licence covers
the specification, the datasets and the model.
