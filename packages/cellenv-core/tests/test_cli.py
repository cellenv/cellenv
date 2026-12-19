"""The `cellenv` command line: what a first-time user types."""
import json
import textwrap

import pytest

from cellenv import __version__, cli, templates

POLICY = {"spec": "cellenv-envelope/1", "id": "t", "version": "1", "blocked_channels": [0]}


@pytest.fixture
def runs(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path / "runs"


def test_version(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["--version"])
    assert e.value.code == 0 and __version__ in capsys.readouterr().out


def test_templates_lists_builtins(capsys):
    assert cli.main(["templates"]) == 0
    out = capsys.readouterr().out
    assert "stim_response@1.0.0" in out and "baseline@" in out
    assert cli.main(["templates", "--json"]) == 0
    assert {t["id"] for t in json.loads(capsys.readouterr().out)} >= {"baseline", "stim_response"}


def test_unknown_template_is_one_line_with_suggestion(capsys):
    assert cli.main(["run", "stim_respons"]) == cli.EXIT_USAGE
    err = capsys.readouterr().err
    assert "Did you mean stim_response" in err and "Traceback" not in err


def test_param_pairs_and_json_merge():
    p = cli.parse_params('{"channels": [1], "trials": 3}', ["channels=[27,28]", "record=true", "label=abc"])
    assert p == {"channels": [27, 28], "trials": 3, "record": True, "label": "abc"}
    with pytest.raises(cli.UsageError):
        cli.parse_params("{bad", None)
    with pytest.raises(cli.UsageError):
        cli.parse_params(None, ["novalue"])


def test_invalid_params_are_listed(runs, capsys):
    code = cli.main(["run", "stim_response", "-P", "channels=[27]", "-P", "amplitude_ua=9", "-P", "foo=1", "--out", str(runs)])
    err = capsys.readouterr().err
    assert code == cli.EXIT_REJECTED
    assert "amplitude_ua:" in err and "foo: unknown parameter" in err


def test_run_runs_show(runs, capsys):
    args = ["run", "stim_response", "-P", "channels=[27,28]", "-P", "trials=3", "-P", "baseline_s=0", "--seed", "1"]
    assert cli.main([*args, "--out", str(runs), "--json"]) == 0
    job = json.loads(capsys.readouterr().out)
    assert job["state"] == "COMPLETED"
    assert cli.main(["runs", "--out", str(runs)]) == 0
    assert job["job"] in capsys.readouterr().out
    assert cli.main(["show", job["job"][:6], "--out", str(runs)]) == 0
    out = capsys.readouterr().out
    assert "chain intact" in out and "stim_response@1.0.0" in out


def test_policy_rejects_before_running(runs, tmp_path, capsys):
    pol = tmp_path / "policy.json"
    pol.write_text(json.dumps(POLICY))
    code = cli.main(["run", "stim_response", "-P", "channels=[0,1]", "-P", "trials=2", "--policy", str(pol), "--out", str(runs)])
    assert code == cli.EXIT_REJECTED
    assert "CHANNELS" in capsys.readouterr().err
    assert not runs.exists() or not any(runs.iterdir())


def test_template_file(runs, tmp_path, capsys):
    f = tmp_path / "my_tpl.py"
    f.write_text(textwrap.dedent('''
        from cellenv import Template, TemplateConfig

        class QuietConfig(TemplateConfig):
            seconds: float = 1.0
            baseline_s: float = 0.0

        class Quiet(Template[QuietConfig]):
            """Just listen."""
            id = "quiet_test"
            title = "Quiet"
            Config = QuietConfig
            stimulates = False

            def run(self, ctx):
                w = ctx.observe(ctx.config.seconds)
                return {"spikes": int(w.counts.sum())}
    '''))
    try:
        assert cli.main(["run", "quiet_test", "-t", str(f), "--out", str(runs), "--json"]) == 0
        assert json.loads(capsys.readouterr().out)["state"] == "COMPLETED"
    finally:
        templates.REGISTRY.pop("quiet_test", None)


def test_register_refuses_duplicates():
    with pytest.raises(ValueError):
        templates.register(type("Dup", (templates.StimResponse,), {"__module__": "elsewhere"}))
    with pytest.raises(TypeError):
        templates.register(object)


def test_doctor(capsys, tmp_path, monkeypatch):
    import cellenv.client
    monkeypatch.setattr(cellenv.client, "CONFIG", tmp_path / "none.json")
    monkeypatch.delenv("CELLENV_URL", raising=False)
    assert cli.main(["doctor"]) == 0
    assert "simulator" in capsys.readouterr().out
