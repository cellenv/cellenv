import json
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from cellenv.cli import main
from cellenv.scaffold import camel, ident, init, pin, slug


def test_names_become_usable_identifiers():
    assert slug("My Protocol") == "my-protocol"
    assert ident("My Protocol") == "my_protocol"
    assert camel("burst-protocol") == "BurstProtocol"
    for bad in ("", "  ", "123", "-"):
        with pytest.raises(ValueError):
            slug(bad)


def test_pin_allows_this_version_and_stops_at_the_next_series():
    from cellenv import __version__
    assert pin().startswith(f">={'.'.join(__version__.split('.')[:2])},<")


@pytest.mark.parametrize("kind", ["template", "backend"])
def test_written_package_is_valid_and_importable(tmp_path, kind):
    root, files = init(kind, "Burst Protocol", tmp_path)
    assert root == tmp_path / "burst-protocol"
    assert "pyproject.toml" in files and "README.md" in files

    meta = tomllib.loads((root / "pyproject.toml").read_text())
    assert meta["project"]["name"] == "burst-protocol"
    group = "cellenv.templates" if kind == "template" else "cellenv.backends"
    target = meta["project"]["entry-points"][group]["burst_protocol"]
    module, obj = target.split(":")
    assert meta["tool"]["hatch"]["build"]["targets"]["wheel"]["packages"] == [f"src/{module}"]

    src = (root / "src" / module / "__init__.py").read_text()
    assert f"class {obj}" in src
    # It must import and compile as written, before anyone edits it.
    out = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(root / 'src')!r}); "
                                                f"import {module}; print({module}.{obj}.__name__)"],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == obj


def test_generated_template_runs_on_the_simulator(tmp_path):
    root, _ = init("template", "burst-protocol", tmp_path)
    sys.path.insert(0, str(root / "src"))
    try:
        from burst_protocol import BurstProtocol
    finally:
        sys.path.pop(0)
    from cellenv import Envelope, JobState, LocalRunner, load_backend

    def runner(policy=None):
        return LocalRunner(load_backend("sim"), out_root=str(tmp_path / "runs"), device_options={"seed": 1}, policy=policy)

    job = runner().submit(BurstProtocol, channels=[27], pulses=3, baseline_s=0)
    runner().run_one(job)
    assert job.state == JobState.COMPLETED, job.error
    assert job.summary["pulses"] == 3

    # the scaffold's plan() is dry-run at submit, so an over-limit job never reaches the device
    job = runner(Envelope(id="lab", max_amplitude_ua=1.0)).submit(BurstProtocol, channels=[27], amplitude_ua=2.0, baseline_s=0)
    assert job.state == JobState.REJECTED and "AMPLITUDE" in job.error


def test_cli_writes_the_package_and_refuses_to_overwrite(tmp_path, capsys):
    assert main(["init", "template", "Burst Protocol", "--dir", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "burst-protocol" in out and "pip install -e ." in out

    assert main(["init", "template", "burst-protocol", "--dir", str(tmp_path)]) == 2
    assert "--force" in capsys.readouterr().err
    assert main(["init", "template", "burst-protocol", "--dir", str(tmp_path), "--force"]) == 0

    assert main(["init", "template", "123", "--dir", str(tmp_path)]) == 2
    assert "start with a letter" in capsys.readouterr().err
    assert not (tmp_path / "123").exists()


def test_backend_scaffold_registers_an_agent_script(tmp_path):
    root, _ = init("backend", "my-device", tmp_path)
    meta = tomllib.loads((root / "pyproject.toml").read_text())
    assert meta["project"]["scripts"]["cellenv-agent-my-device"] == "cellenv_protocol.cli:main"
    assert "cellenv-protocol" in " ".join(meta["project"]["dependencies"])
    assert Path(root / "tests").is_dir()


def test_a_generated_backend_keeps_its_options_out_of_the_result(tmp_path):
    """The manifest is shared and sent to a server, and an adapter's options carry tokens."""
    root, _ = init("backend", "rig link", tmp_path)
    module = "cellenv_backend_rig_link"
    out = subprocess.run([sys.executable, "-c",
                          f"import sys, json; sys.path.insert(0, {str(root / 'src')!r}); "
                          f"import {module} as m; "
                          "d = m.RigLinkBackend().open(host='rig.local', token='TEST-SECRET-123'); "
                          "print(json.dumps(d.info()))"], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    info = json.loads(out.stdout)
    assert "TEST-SECRET-123" not in out.stdout
    assert info["options"] == ["host", "token"]              # which options it was given, not what they were
    assert info["channel_count"] == 64                       # what the health score needs to know
