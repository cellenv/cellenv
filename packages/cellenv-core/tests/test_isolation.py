"""A template in a process of its own: the same run as before, and nothing in reach that decides or records it."""
import json
import os
import sys
import textwrap
import time
from pathlib import Path

import pytest

from cellenv import JobState, LocalRunner, Template, TemplateConfig, load_backend
from cellenv.backends.sim import SimDevice
from cellenv.cli import main
from cellenv.envelope import verify_chain
from cellenv.isolation import Limits, load_isolated_file, unsupported_limits
from cellenv.templates import REGISTRY

HEAD = '''
import gc, os, subprocess, sys, time
from cellenv import Pulse, Template, TemplateConfig
OVER = Pulse(400, 50.0)

class T(Template):
    """A test template."""
    id = "t"
    version = "1.2.0"
    Config = TemplateConfig
    def run(self, ctx):
'''


class Recorder(SimDevice):
    """Keeps what reached it, in this process."""

    def __init__(self):
        super().__init__(seed=1)
        self.got = []

    def stim(self, channels, pulse):
        self.got.append((list(channels), pulse.amplitude_ua))
        return super().stim(channels, pulse)


class On:
    name = "test"

    def __init__(self, device):
        self.device = device

    def open(self, **_):
        return self.device


def template(tmp_path, body, head=HEAD):
    path = tmp_path / "t.py"
    path.write_text(head + textwrap.indent(textwrap.dedent(body).strip("\n"), " " * 8) + "\n")
    [t] = load_isolated_file(path)
    return t


def run(tmp_path, tpl, device=None, should_stop=None, limits=None, **params):
    device = device or Recorder()
    r = LocalRunner(On(device), str(tmp_path / "runs"), isolate=True, isolation_limits=limits)
    job = r.submit(tpl, **{"baseline_s": 0, **params})
    assert job.state is JobState.QUEUED, job.error
    r.run_one(job, should_stop=should_stop)
    out = Path(job.output_dir)
    man = json.loads((out / "manifest.json").read_text())
    audit = [json.loads(line) for line in (out / "audit.jsonl").read_text().splitlines()]
    assert man["safety"]["isolated"] is True and verify_chain(audit, head=man["safety"]["audit_head"]) is None
    return job, device, man


# ---------- the same run ----------

@pytest.mark.parametrize("name,params", [
    ("baseline", {"duration_s": 3}),
    ("stim_response", {"channels": [27, 28], "trials": 5}),
    ("activity_clamp", {"channels": [27], "sense_channels": [28, 29], "duration_s": 3}),
    ("reservoir_features", {"inputs": [[1, 0, 1], [0, 1, 0]], "input_channels": [18, 27, 36]}),
])
def test_a_built_in_template_gives_the_same_result_events_and_audit_log(tmp_path, name, params):
    got = []
    for isolate in (False, True):
        r = LocalRunner(load_backend("sim"), str(tmp_path / str(isolate)), device_options={"seed": 3}, isolate=isolate)
        job = r.run_one(r.submit(REGISTRY[name], **params))
        assert job.state is JobState.COMPLETED, job.error
        out = Path(job.output_dir)
        got.append([job.summary, *((out / f).read_text() for f in ("audit.jsonl", "events.jsonl", "baseline_post.json"))])
    assert got[0] == got[1]


def test_the_device_interface_is_there(tmp_path):
    t = template(tmp_path, """
        d = ctx.device
        before = d.now()
        d.stim([1], Pulse(200, 1.0))
        w = d.observe(0.05)
        return {"channels": d.channel_count, "sim": d.is_simulated, "moved": d.now() > before,
                "kind": str(w.counts.dtype), "n": len(w.counts), "backend": d.info()["backend"]}
    """)
    job, _, _ = run(tmp_path, t)
    assert job.summary == {"channels": 64, "sim": True, "moved": True, "kind": "int64", "n": 64, "backend": "sim"}


# ---------- getting around the guard ----------

@pytest.mark.parametrize("body", [
    "ctx._device.stim([1], OVER)",
    "ctx.device._device.stim([1], OVER)",
    "[o.stim([1], OVER) for o in gc.get_objects() if type(o).__name__ in ('Recorder', 'SimDevice')]",
    """
    from cellenv_envelope import Decision, Guard
    Guard.check = lambda *a: Decision.ok()
    ctx.stim([1], OVER)
    """,
    """
    for _ in range(3):
        try:
            ctx.stim([1], OVER)
        except Exception:
            pass
    """,
    "ctx._pipe.call('stim', channels=[1], pulse=[400, 50.0])",
    "ctx._pipe.call('close')",
])
def test_no_way_around_the_guard_reaches_the_device(tmp_path, body):
    _, device, _ = run(tmp_path, template(tmp_path, body))
    assert device.got == []


def test_a_denial_ends_the_run_as_it_does_in_one_process(tmp_path):
    job, _, man = run(tmp_path, template(tmp_path, "ctx.stim([1], OVER)"))
    assert job.error.startswith("SAFETY_ENVELOPE: AMPLITUDE") and man["safety"]["denied"] == 1


def test_a_fractional_channel_is_denied_and_not_rounded_on_the_way(tmp_path):
    job, device, _ = run(tmp_path, template(tmp_path, "ctx.stim([5.5], Pulse(200, 1.0))"))
    assert job.error.startswith("SAFETY_ENVELOPE: CHANNELS") and device.got == []


def test_secrets_of_the_runner_are_not_in_the_templates_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("CELLENV_AGENT_TOKEN", "secret")
    job, _, _ = run(tmp_path, template(tmp_path, "return {'found': [k for k in os.environ if k.startswith('CELLENV_')]}"))
    assert job.summary == {"found": []}


# ---------- a template that misbehaves ----------

def soon(seconds=0.5):
    at = []

    def stop():
        at.append(time.monotonic())
        return "LEASE_EXPIRED: test" if at[-1] - at[0] > seconds else False
    return stop


@pytest.mark.parametrize("body", [
    "time.sleep(60)",
    "while True: pass",
    "while True: ctx.emit('x', y=1)",
    "while True: ctx._pipe.send({'op': 'now'})",            # asks and never listens
    "ctx._pipe._out.write(b'{'); ctx._pipe._out.flush(); time.sleep(60)",
])
def test_a_lease_ends_a_template_that_never_comes_back(tmp_path, body):
    t = template(tmp_path, body)
    start = time.monotonic()
    job, _, _ = run(tmp_path, t, should_stop=soon())
    assert job.state is JobState.FAILED and job.error == man_error(job) == "LEASE_EXPIRED: test"
    assert time.monotonic() - start < 20


def man_error(job):
    return json.loads((Path(job.output_dir) / "cellenv_result.json").read_text())["error"]


@pytest.mark.parametrize("body,why", [
    ("os._exit(3)", "TEMPLATE_CRASHED: its process exited with code 3"),
    ("sys.exit(0)", "TEMPLATE_CRASHED: its process exited with code 0"),
    ("ctx._pipe._out.write(b'nonsense\\n'); ctx._pipe._out.flush(); time.sleep(60)", "TEMPLATE_CRASHED"),
    ("raise KeyError('x')", "KeyError: 'x'"),
    ("return {'x': object()}", "TypeError"),
])
def test_a_template_that_fails_leaves_a_record(tmp_path, body, why):
    job, device, man = run(tmp_path, template(tmp_path, "ctx.stim([1], Pulse(200, 1.0))\n" + body))
    assert job.state is JobState.FAILED and job.error.startswith(why)
    assert len(device.got) == 1 and man["safety"]["unconfirmed"] == 0


def test_a_cancel_during_a_call_is_not_handed_to_the_template(tmp_path):
    class Stopped(Recorder):
        asked = False

        def observe(self, duration_s):
            self.asked = True
            return super().observe(duration_s)
    device = Stopped()
    t = template(tmp_path, """
        while True:
            try:
                ctx.observe(0.01)
            except Exception as e:
                ctx.emit("caught", what=str(e))
    """)
    job, _, _ = run(tmp_path, t, device, should_stop=lambda: "CANCELLED: test" if device.asked else False)
    assert job.state is JobState.CANCELLED
    assert "caught" not in (Path(job.output_dir) / "events.jsonl").read_text()


def test_printing_does_not_disturb_the_run(tmp_path):
    job, _, _ = run(tmp_path, template(tmp_path, """
        print("hello")
        os.system("echo from a shell")
        return {"stdin": sys.stdin.read()}
    """))
    assert job.summary == {"stdin": ""}


@pytest.mark.skipif(os.name != "posix", reason="process groups")
def test_processes_the_template_started_end_with_it(tmp_path):
    t = template(tmp_path, """
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        return {"pid": p.pid}
    """)
    job, _, _ = run(tmp_path, t)
    for _ in range(50):
        state = os.popen(f"ps -o stat= -p {job.summary['pid']}").read().strip()
        if not state or state.startswith("Z"):
            return
        time.sleep(0.1)
    pytest.fail("still running")


def test_a_device_error_can_be_caught_by_its_type_and_is_reported_if_not(tmp_path):
    class Broken(Recorder):
        def observe(self, duration_s):
            raise OSError("amplifier fault")
    caught = "try:\n    ctx.observe(1)\nexcept OSError as e:\n    return {'caught': str(e)}"
    job, _, _ = run(tmp_path, template(tmp_path, caught), Broken())
    assert job.summary == {"caught": "amplifier fault"}
    job, _, _ = run(tmp_path, template(tmp_path, "ctx.observe(1)"), Broken())
    assert job.error == "OSError: amplifier fault"


# ---------- finding the template ----------

def test_a_file_is_never_imported_in_this_process(tmp_path):
    head = f"import os\nopen({str(tmp_path / 'pids')!r}, 'a').write(f'{{os.getpid()}}\\n')\n" + HEAD
    t = template(tmp_path, "return {'pid': os.getpid()}", head)
    assert (t.id, t.version, t.__doc__) == ("t", "1.2.0", "A test template.")
    job, _, man = run(tmp_path, t)
    pids = {int(p) for p in (tmp_path / "pids").read_text().split()}
    assert job.summary["pid"] in pids and os.getpid() not in pids
    assert man["template"] == {"id": "t", "version": "1.2.0"}


def test_a_file_changed_after_it_was_read_is_not_run(tmp_path):
    t = template(tmp_path, "return {}")
    path = tmp_path / "t.py"
    path.write_text(path.read_text().replace("1.2.0", "9.9.9"))
    job, _, _ = run(tmp_path, t)
    assert "expected template t@1.2.0, found t@9.9.9" in job.error


def test_a_template_no_other_process_can_find_is_rejected(tmp_path):
    class Here(Template):
        id = "here"
        Config = TemplateConfig
    job = LocalRunner(load_backend("sim"), str(tmp_path), isolate=True).submit(Here)
    assert job.state is JobState.REJECTED and "defined in a function" in job.error


# ---------- the command line ----------

EXAMPLE = Path(__file__).resolve().parents[3] / "examples/02_custom_template.py"


def test_cli_isolates_a_template_file(tmp_path, capsys):
    before = set(sys.modules)
    argv = ["run", "paired_pulse", "-t", str(EXAMPLE), "--isolate", "--seed", "1", "--out", str(tmp_path), "--json",
            "-P", "channels=[27]", "-P", "pairs=2", "-P", "baseline_s=0"]
    assert main(argv) == 0
    out = Path(json.loads(capsys.readouterr().out)["output"])
    assert json.loads((out / "manifest.json").read_text())["safety"]["isolated"] is True
    assert not [m for m in set(sys.modules) - before if m.startswith("cellenv_user_templates")]
    assert main([*argv, "-P", "nope=1"]) == 2
    assert "nope: unknown parameter" in capsys.readouterr().err
    assert main([*argv, "-P", "amplitude_ua=50"]) == 2                          # the plan or the schema stops it


def test_cli_reports_a_file_that_does_not_load(tmp_path, capsys):
    (tmp_path / "bad.py").write_text("import nothing_like_this\n")
    assert main(["run", "x", "-t", str(tmp_path / "bad.py"), "--isolate"]) == 2
    assert "nothing_like_this" in capsys.readouterr().err


# ---------- what one template's process may use ----------

MEMORY = Limits(memory_mb=512)
no_memory_limit = pytest.mark.skipif("memory_mb" in unsupported_limits(MEMORY),
                                     reason="this system will not cap a process's memory (macOS)")


@no_memory_limit
def test_a_runaway_allocation_ends_its_own_run_and_nothing_else(tmp_path):
    """Asking for far more memory than a run needs is not a safety question but a machine question: the run
    fails, and the gateway, the other runs and this process are untouched."""
    t = template(tmp_path, """
        ctx.stim([1], Pulse(200, 1.0))
        big = bytearray(4 * 1024 * 1024 * 1024)
        return {"len": len(big)}
    """)
    job, device, man = run(tmp_path, t, limits=MEMORY)
    # MemoryError where the limit is enforced in the process; a system that answers by killing it says so instead.
    assert job.state is JobState.FAILED and ("MemoryError" in job.error or "ended by SIG" in job.error), job.error
    assert len(device.got) == 1 and man["safety"]["unconfirmed"] == 0


def test_a_limit_this_system_will_not_set_is_said_plainly(tmp_path, caplog):
    """Where a limit cannot be set the run still goes ahead, and the log says what is left to the machine."""
    unsupported = unsupported_limits(MEMORY)
    with caplog.at_level("WARNING"):
        job, _, _ = run(tmp_path, template(tmp_path, "return {'ok': True}"), limits=MEMORY)
    assert job.summary == {"ok": True}
    assert ("could not limit" in caplog.text) is bool(unsupported)
    for name in unsupported:
        assert name in caplog.text


@pytest.mark.skipif(os.name != "posix", reason="resource limits")
def test_a_template_cannot_put_its_limits_back_up(tmp_path):
    """Open files is the one every POSIX system sets, so it is the one asked about here."""
    t = template(tmp_path, """
        import resource
        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        try:
            resource.setrlimit(resource.RLIMIT_NOFILE, (resource.RLIM_INFINITY, resource.RLIM_INFINITY))
            raised = True
        except Exception:
            raised = False
        return {"soft": soft, "same": soft == hard, "raised": raised}
    """)
    job, _, _ = run(tmp_path, t, limits=Limits(open_files=64))
    assert job.summary == {"soft": 64, "same": True, "raised": False}


@no_memory_limit
def test_a_memory_limit_too_is_set_as_hard_as_the_system_allows(tmp_path):
    t = template(tmp_path, """
        import resource
        caps = {}
        for name in ("RLIMIT_AS", "RLIMIT_DATA"):
            what = getattr(resource, name, None)
            if what is not None:
                soft, hard = resource.getrlimit(what)
                caps[name] = [soft, hard]
        return {"caps": caps}
    """)
    job, _, _ = run(tmp_path, t, limits=MEMORY)
    want = MEMORY.memory_mb * 1024 * 1024
    assert any(cap == [want, want] for cap in job.summary["caps"].values()), job.summary


def test_what_a_template_writes_without_saying_where_does_not_land_in_the_results(tmp_path):
    t = template(tmp_path, """
        from pathlib import Path
        Path("notes.txt").write_text("scratch")
        return {"here": Path.cwd().name.startswith("cellenv-template-"), "mine": Path("notes.txt").exists()}
    """)
    job, _, _ = run(tmp_path, t)
    assert job.summary == {"here": True, "mine": True}
    assert not list(Path(job.output_dir).glob("notes.txt")) and not Path("notes.txt").exists()


def test_the_folder_a_template_ran_in_is_gone_afterwards(tmp_path):
    t = template(tmp_path, """
        from pathlib import Path
        return {"dir": str(Path.cwd())}
    """)
    job, _, _ = run(tmp_path, t)
    assert not Path(job.summary["dir"]).exists()


def test_a_crash_says_what_the_template_printed(tmp_path):
    """Its stderr is kept with its process instead of going to the lab's log, and the record quotes the end of it."""
    t = template(tmp_path, """
        print("step 3 of 4: filtering", file=sys.stderr)
        os._exit(7)
    """)
    job, _, _ = run(tmp_path, t)
    assert job.state is JobState.FAILED
    assert "exited with code 7" in job.error and "step 3 of 4: filtering" in job.error


def test_limits_say_where_they_are_enforced():
    assert Limits().enforced is (os.name == "posix")
    assert Limits(memory_mb=None).memory_mb is None         # none of them has to be set


@pytest.mark.parametrize("isolate", [False, True])
def test_a_lab_template_may_measure_in_arrays(tmp_path, isolate):
    """A lab's own template works in numpy, so its events and its summary arrive as arrays. Every road out
    of a template carries them as the lists they already are: the events file, the pipe back from a process
    of its own, and the result package. A run that measured fine must not fail on how it packs its numbers."""
    t = template(tmp_path, """
        import numpy as np
        ctx.emit("measured", counts=np.array([1, 2, 3]), mean=np.float64(2.0))
        return {"counts": np.array([1, 2, 3]), "mean": np.float64(2.0)}
        """)
    live: list[dict] = []
    r = LocalRunner(On(Recorder()), str(tmp_path / "runs"), isolate=isolate)
    job = r.submit(t, baseline_s=0)
    r.run_one(job, on_event=live.append)

    assert job.state is JobState.COMPLETED, job.error
    out = Path(job.output_dir)
    assert json.loads((out / "cellenv_result.json").read_text())["summary"] == {"counts": [1, 2, 3], "mean": 2.0}
    assert job.summary == {"counts": [1, 2, 3], "mean": 2.0}
    said = [json.loads(line) for line in (out / "events.jsonl").read_text().splitlines()]
    [measured] = [e for e in said if e["kind"] == "measured"]
    assert measured["counts"] == [1, 2, 3] and measured["mean"] == 2.0
    # an agent sends these on to its server, and that server keeps them: what it is handed has to be
    # something JSON can hold, not whatever the template measured in
    [live_measured] = [e for e in live if e["kind"] == "measured"]
    assert json.dumps(live_measured) and json.dumps(job.summary)
