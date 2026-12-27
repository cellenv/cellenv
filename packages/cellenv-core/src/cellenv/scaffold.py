"""`cellenv init`: write a working package for a new template or a new device backend.

What it writes installs, imports and tests straight away, so the first `pytest` run passes and the new
template or backend shows up in `cellenv templates` / `cellenv doctor` after `pip install -e .`. Everything
a person has to replace is marked with `TODO`.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import __version__

KINDS = ("template", "backend")


def slug(name: str) -> str:
    """`My Protocol` -> `my-protocol`: a distribution name people can type."""
    s = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    if not s or not s[0].isalpha():
        raise ValueError(f"'{name}' is not usable as a package name: start with a letter, e.g. burst-protocol")
    return s


def ident(name: str) -> str:
    """`my-protocol` -> `my_protocol`: an importable module name."""
    return slug(name).replace("-", "_")


def camel(name: str) -> str:
    """`my-protocol` -> `MyProtocol`: a class name."""
    return "".join(p.title() for p in slug(name).split("-"))


def pin() -> str:
    """Depend on the series this CLI belongs to, so a scaffold made today keeps working."""
    major, minor, *_ = __version__.split(".")
    return f">={major}.{minor},<{int(major) + 1 if major != '0' else 0}.{int(minor) + 1 if major == '0' else 0}"


def _pyproject(kind: str, dist: str, module: str, cls: str, entry_id: str) -> str:
    group, obj = ("cellenv.templates", cls) if kind == "template" else ("cellenv.backends", f"{cls}Backend")
    deps = f'"cellenv{pin()}"' if kind == "template" else f'"cellenv{pin()}", "cellenv-protocol{pin()}"'
    scripts = "" if kind == "template" else f"""
[project.scripts]
cellenv-agent-{dist} = "cellenv_protocol.cli:main"
"""
    return f"""[project]
name = "{dist}"
version = "0.1.0"
description = "TODO: one line about this {kind} for Cellenv"
readme = "README.md"
license = "Apache-2.0"
requires-python = ">=3.11"
dependencies = [{deps}]

[project.entry-points."{group}"]
{entry_id} = "{module}:{obj}"
{scripts}
[build-system]
requires = ["hatchling>=1.27"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/{module}"]
"""


def _template_module(cls: str, entry_id: str) -> str:
    return f'''"""A Cellenv experiment template. Run it with: cellenv run {entry_id} -P \'channels=[27]\'"""
from typing import Annotated

import numpy as np
from pydantic import Field

from cellenv import Envelope, Pulse, Template, TemplateConfig


class {cls}Config(TemplateConfig):
    """Parameters, validated before anything runs. Every field needs a range: it is the first safety check."""

    channels: Annotated[list[int], Field(min_length=1, max_length=8)]
    pulses: Annotated[int, Field(ge=1, le=500)] = 10
    width_us: Annotated[int, Field(ge=20, le=400, multiple_of=20)] = 200
    amplitude_ua: Annotated[float, Field(gt=0, le=3.0)] = 1.5
    iti_s: Annotated[float, Field(ge=0.2, le=10)] = 1.0
    window_ms: Annotated[int, Field(ge=10, le=500)] = 100

    def estimate_duration_s(self) -> float:
        return 2 * self.baseline_s + self.pulses * self.iti_s


class {cls}(Template[{cls}Config]):
    """TODO: one line, shown in `cellenv templates` and the console catalog."""

    id = "{entry_id}"
    title = "TODO: short name"
    Config = {cls}Config
    # The template's own ceiling. It is intersected with the lab and project policies: the strictest wins.
    envelope = Envelope(max_amplitude_ua=3.0, max_width_us=400, max_charge_per_run_nc=5_000.0)

    def plan(self, cfg):
        """Every pulse this config can deliver, so a job over a limit is rejected before it is queued.

        For a closed loop, return the worst case: what runs is then always a subset of what was checked."""
        return [(i * cfg.iti_s, list(cfg.channels), Pulse(cfg.width_us, cfg.amplitude_ua))
                for i in range(cfg.pulses)]

    def run(self, ctx):
        """TODO: the experiment. ctx.stim is checked by the guard; ctx.observe blocks and returns spikes."""
        cfg = ctx.config
        pulse = Pulse(cfg.width_us, cfg.amplitude_ua)
        win_s = cfg.window_ms / 1000
        counts = []
        for i in range(cfg.pulses):
            ctx.stim(cfg.channels, pulse)
            counts.append(ctx.observe(win_s).counts)
            ctx.emit("trial", i=i, spikes=int(counts[-1].sum()))
            ctx.progress(i + 1, cfg.pulses)
            if cfg.iti_s > win_s:
                ctx.observe(cfg.iti_s - win_s)
        ev = np.array(counts)
        return {{"pulses": cfg.pulses,
                "mean_spikes_per_pulse": round(float(ev.sum(axis=1).mean()), 3),
                "mean_per_channel": [round(float(x), 3) for x in ev.mean(axis=0)]}}
'''


def _template_test(module: str, cls: str) -> str:
    return f'''from cellenv import Envelope, JobState, LocalRunner, load_backend

from {module} import {cls}


def runner(tmp_path, policy=None):
    return LocalRunner(load_backend("sim"), out_root=str(tmp_path), device_options={{"seed": 1}}, policy=policy)


def test_runs_on_the_simulator(tmp_path):
    job = runner(tmp_path).submit({cls}, channels=[27], pulses=3, baseline_s=0)
    runner(tmp_path).run_one(job)
    assert job.state == JobState.COMPLETED, job.error
    assert job.summary["pulses"] == 3


def test_a_lab_policy_rejects_it_before_it_runs(tmp_path):
    # The guard dry-runs plan() at submit, so an unsafe job never reaches the device.
    lab = Envelope(id="lab", max_amplitude_ua=1.0)
    job = runner(tmp_path, lab).submit({cls}, channels=[27], amplitude_ua=2.0, pulses=3, baseline_s=0)
    assert job.state == JobState.REJECTED and "AMPLITUDE" in job.error
'''


def _backend_module(cls: str, entry_id: str) -> str:
    return f'''"""A Cellenv backend: it maps one device onto the seven calls Cellenv makes.

Keep the vendor\'s timestamps, frames and units inside this file. Cellenv sees seconds, channel indices
0 to channel_count - 1, microseconds and microamps.
"""
from __future__ import annotations

import time

import numpy as np

from cellenv import SpikeWindow
from cellenv.envelope import Pulse


class {cls}Device:
    """One open session on one culture."""

    channel_count = 64
    is_simulated = False          # must be True for anything that is not living tissue

    def __init__(self, **options):
        self.options = options
        self._t0 = time.monotonic()
        # TODO: open the vendor session here.

    def now(self) -> float:
        """Seconds since this session was opened."""
        return time.monotonic() - self._t0

    def stim(self, channels: list[int], pulse: Pulse) -> float:
        """Deliver one charge-balanced biphasic pulse and return the time it went out.

        Cellenv has already admitted this pulse. Never widen it: deliver it or raise."""
        raise NotImplementedError("TODO: call the vendor API, then return self.now()")

    def observe(self, duration_s: float) -> SpikeWindow:
        """Block for duration_s and return what was seen in that window."""
        start = self.now()
        raise NotImplementedError(
            "TODO: collect spikes for duration_s, then return "
            "SpikeWindow(start, self.now(), np.zeros(self.channel_count), [])"
        )
        return SpikeWindow(start, self.now(), np.zeros(self.channel_count), [])   # noqa: B012 (shape reference)

    def start_recording(self, path: str) -> None:
        raise NotImplementedError("TODO: start writing the vendor\'s raw recording to path")

    def stop_recording(self) -> str | None:
        """Return the path written, or None if nothing was recorded."""
        return None

    def info(self) -> dict:
        """Model, firmware and serial. This goes into every result manifest.

        Never put an option's value in here. The manifest is written into the result package, shared, and
        sent on to a server, and options carry tokens, passwords and host names. Name what you must."""
        return {{"backend": "{entry_id}", "channel_count": self.channel_count,
                "options": sorted(self.options)}}

    def close(self) -> None:
        """Always leave the device safe: stimulation off, session released."""


class {cls}Backend:
    name = "{entry_id}"

    def open(self, **options) -> {cls}Device:
        return {cls}Device(**options)
'''


def _backend_test(module: str, cls: str, entry_id: str) -> str:
    return f'''import pytest

from cellenv import JobState, LocalRunner, load_backend
from cellenv.templates import REGISTRY

from {module} import {cls}Device  # noqa: F401  (import check)

# TODO: remove this skip once stim() and observe() are implemented.
pytestmark = pytest.mark.skip(reason="implement the device first")


def test_the_standard_templates_run(tmp_path):
    """The bar for a backend: the built-in templates run on it unchanged."""
    r = LocalRunner(load_backend("{entry_id}"), out_root=str(tmp_path))
    for tpl, params in ((REGISTRY["baseline"], {{"duration_s": 2, "baseline_s": 0}}),
                        (REGISTRY["stim_response"], {{"channels": [27], "trials": 3, "baseline_s": 0}})):
        job = r.submit(tpl, **params)
        r.run_one(job)
        assert job.state == JobState.COMPLETED, job.error
'''


def _readme(kind: str, dist: str, module: str, entry_id: str) -> str:
    if kind == "template":
        use = f"""```bash
cellenv templates                     # {entry_id} is listed
cellenv run {entry_id} -P 'channels=[27]' -P pulses=5
cellenv show <run id>                 # result, safety summary, audit chain
```"""
        next_steps = f"""1. `src/{module}/__init__.py`: the parameters, `plan()` and `run()`.
2. `tests/test_{module}.py`: keep both tests passing, and add one per behaviour you add.
3. Publish it to PyPI and anyone who installs it gets the template in their own Cellenv."""
        docs = "https://github.com/cellenv/cellenv/blob/main/docs/writing-templates.md"
    else:
        use = f"""```bash
cellenv doctor                        # {entry_id} is listed under backends
cellenv run stim_response --backend {entry_id} -P 'channels=[27]'
cellenv-agent-{dist} --gateway https://lab.example --backend {entry_id}   # connect it to a lab server
```"""
        next_steps = f"""1. `src/{module}/__init__.py`: `stim`, `observe` and the recording calls.
2. `tests/test_{module}.py`: drop the skip; the built-in templates must run on your device.
3. Add the device's own hard limits as a policy file and pass `--policy`, so they apply before the lab's."""
        docs = "https://github.com/cellenv/cellenv/blob/main/docs/writing-backends.md"
    return f"""# {dist}

TODO: one line about this {kind}.

## Install

```bash
pip install -e .
```

## Use

{use}

## What to change

{next_steps}

Guide: {docs}

## Safety

Every pulse goes through the Cellenv safety envelope: the job is checked when it is submitted and each pulse
again before the device is touched. Nothing here may widen a limit, and a denial must stop the run.

## License

TODO: pick one. Apache-2.0 matches Cellenv itself.
"""


def init(kind: str, name: str, parent: Path = Path("."), force: bool = False) -> tuple[Path, list[str]]:
    """Write the package. Returns its folder and the files written, relative to it."""
    if kind not in KINDS:
        raise ValueError(f"unknown kind '{kind}': use one of {', '.join(KINDS)}")
    dist = slug(name)
    module = ident(name) if kind == "template" else f"cellenv_backend_{ident(name)}"
    cls = camel(name)
    entry_id = ident(name)
    root = parent / dist
    if root.exists() and any(root.iterdir()) and not force:
        raise FileExistsError(f"{root} exists and is not empty; use --force to write into it")

    files = {
        "pyproject.toml": _pyproject(kind, dist, module, cls, entry_id),
        "README.md": _readme(kind, dist, module, entry_id),
        ".gitignore": "__pycache__/\n*.egg-info/\n.venv/\ndist/\ncellenv-runs/\n",
        f"src/{module}/__init__.py": _template_module(cls, entry_id) if kind == "template" else _backend_module(cls, entry_id),
        f"tests/test_{module}.py": _template_test(module, cls) if kind == "template" else _backend_test(module, cls, entry_id),
    }
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return root, sorted(files)
