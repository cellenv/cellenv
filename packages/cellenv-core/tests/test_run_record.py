"""However a run ends, it leaves a record that says what reached the device and how it ended."""
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from cellenv import JobState, LocalRunner, RunInProgress, SpikeWindow, Template, TemplateConfig, recover_run, unfinished_runs
from cellenv.backends.sim import SimDevice
from cellenv.cli import main
from cellenv.envelope import Policy, verify_chain
from cellenv.templates import REGISTRY

SR = REGISTRY["stim_response"]


class On:
    """A backend that opens whatever the test gives it."""
    name = "test"

    def __init__(self, open_):
        self.open_ = open_

    def open(self, **_):
        return self.open_()


def run(tmp_path, open_, template=SR, should_stop=None, policy=None, **params):
    if template is SR:
        params = {"channels": [27], "trials": 3, **params}
    r = LocalRunner(On(open_), str(tmp_path), policy=policy)
    job = r.submit(template, **{"baseline_s": 0, **params})
    assert job.state is JobState.QUEUED, job.error
    r.run_one(job, should_stop=should_stop)
    return job, *read(Path(job.output_dir))


def read(out: Path):
    man = json.loads((out / "manifest.json").read_text())
    audit = [json.loads(line) for line in (out / "audit.jsonl").read_text().splitlines()]
    assert verify_chain(audit, head=man["safety"]["audit_head"]) is None
    assert not (out / "run.json").exists() and not (out / "run.lock").exists()
    assert {f["name"] for f in man["files"]} == {p.name for p in out.iterdir()} - {"manifest.json"}
    return man, audit


def raising(name, error):
    def method(self, *_):
        raise error
    return type("Device", (SimDevice,), {name: method})


# ---------- the device fails outside a pulse ----------

def test_a_device_that_does_not_open_is_a_failed_run(tmp_path):
    def no():
        raise OSError("usb gone")
    job, man, audit = run(tmp_path, no)
    assert job.state is JobState.FAILED and job.error == "DEVICE_OPEN: OSError: usb gone"
    assert man["state"] == "FAILED" and man["device"]["opened"] is False
    assert [e["kind"] for e in audit] == ["open"]


def test_a_device_that_does_not_close_is_not_a_completed_run(tmp_path):
    job, man, _ = run(tmp_path, raising("close", OSError("stuck")))
    assert job.state is JobState.FAILED and job.error == "DEVICE_CLOSE: OSError: stuck"
    assert man["total_charge_nc"] > 0 and job.summary["trials"] == 3           # what it measured is kept


def test_a_recording_that_does_not_stop_does_not_hide_why_the_run_ended(tmp_path):
    job, man, _ = run(tmp_path, raising("stop_recording", OSError("disk full")), should_stop=lambda: True, record=True)
    assert job.state is JobState.CANCELLED and man["state"] == "CANCELLED"
    assert job.error.startswith("CANCELLED") and "DEVICE_STOP_RECORDING" in job.error


def test_ctrl_c_is_recorded_and_still_stops_the_program(tmp_path):
    with pytest.raises(KeyboardInterrupt):
        run(tmp_path, raising("observe", KeyboardInterrupt()))
    [out] = tmp_path.iterdir()
    man, audit = read(out)
    assert man["state"] == "CANCELLED" and audit[-1]["kind"] == "stim_delivered"


def test_a_summary_that_is_not_json_fails_the_run_and_keeps_the_record(tmp_path):
    class Bad(Template):
        id = "bad"
        Config = TemplateConfig

        def run(self, ctx):
            return {"x": {object()}}            # not a number, not a list: nothing a package can say
    job, man, _ = run(tmp_path, SimDevice, template=Bad)
    assert job.state is JobState.FAILED and man["state"] == "FAILED" and job.error.startswith("TypeError")


def test_a_summary_that_holds_an_array_is_written_as_the_list_it_is(tmp_path):
    """A template built on arrays answers with them, and a run that measured fine must not fail over how
    the numbers it measured are held in memory."""
    class Arrayish(Template):
        id = "arrayish"
        Config = TemplateConfig

        def run(self, ctx):
            return {"counts": np.zeros(2), "n": np.int64(2)}
    job, _, _ = run(tmp_path, SimDevice, template=Arrayish)
    assert job.state is JobState.COMPLETED, job.error
    assert json.loads((Path(job.output_dir) / "cellenv_result.json").read_text())["summary"] == {
        "counts": [0.0, 0.0], "n": 2}


# ---------- what was admitted and what was delivered ----------

def test_admitted_and_delivered_are_counted_apart(tmp_path):
    class Fails(SimDevice):
        n = 0

        def stim(self, channels, pulse):
            self.n += 1
            if self.n == 3:
                raise OSError("amplifier fault")
            return super().stim(channels, pulse)
    job, man, audit = run(tmp_path, Fails)
    one = audit[1]["charge_nc"]
    assert job.state is JobState.FAILED and man["safety"]["failed"] == 1 and man["safety"]["unconfirmed"] == 0
    assert man["total_charge_nc"] == pytest.approx(3 * one)                   # budgets count what was admitted
    assert man["safety"]["delivered_charge_nc"] == pytest.approx(2 * one)


def test_the_delivery_time_the_device_reports_is_recorded(tmp_path):
    class Late(SimDevice):
        def stim(self, channels, pulse):
            return super().stim(channels, pulse) + 0.004
    _, _, audit = run(tmp_path, Late, trials=1)
    assert audit[2]["kind"] == "stim_delivered" and audit[2]["stim_seq"] == audit[1]["seq"]
    assert audit[2]["t_s"] - audit[1]["t_s"] == pytest.approx(0.004)


def test_a_channel_the_open_device_does_not_have_is_denied(tmp_path):
    class Small(SimDevice):
        def __init__(self, **kw):
            super().__init__(**{**kw, "layout": "probe-32"})      # a 32-site shank, so channel 60 is not there

        def stim(self, channels, pulse):
            raise AssertionError("the pulse reached the device")

        def observe(self, duration_s):
            return SpikeWindow(0.0, duration_s, np.zeros(32), [])
    job, man, _ = run(tmp_path, Small, channels=[60], policy=Policy(blocked_channels=frozenset({7, 63})))
    assert job.error.startswith("SAFETY_ENVELOPE: CHANNELS")
    recorded = Policy.from_dict(json.loads((Path(job.output_dir) / "policy.json").read_text()))
    assert recorded.channel_count == 32 and recorded.digest == man["safety"]["policy"]["digest"]


# ---------- the process dies ----------

KILLED = """
import os, sys
from cellenv import LocalRunner
from cellenv.backends.sim import SimDevice
from cellenv.templates import REGISTRY

class Dies(SimDevice):
    n = 0
    def stim(self, channels, pulse):
        self.n += 1
        if self.n == 3:
            os._exit(9)                 # no cleanup of any kind, as when a process is killed
        return super().stim(channels, pulse)

class B:
    name = "test"
    def open(self, **_):
        return Dies()

r = LocalRunner(B(), sys.argv[1], audit_key=b"k")
r.run_one(r.submit(REGISTRY["stim_response"], channels=[27], trials=9, baseline_s=0))
"""


@pytest.fixture
def killed(tmp_path):
    assert subprocess.run([sys.executable, "-c", KILLED, str(tmp_path)], check=False).returncode == 9
    [out] = unfinished_runs(tmp_path)
    return out


def test_a_killed_run_is_recovered_with_every_pulse_it_let_through(killed):
    man = recover_run(killed)
    assert man["state"] == "FAILED" and man["safety"]["unconfirmed"] == 1     # the device had the third
    _, audit = read(killed)
    assert [e["kind"] for e in audit] == ["open", *["stim", "stim_delivered"] * 2, "stim"]
    assert verify_chain(audit, b"k", man["safety"]["audit_head"]) is None
    assert man["safety"]["delivered_charge_nc"] == pytest.approx(man["total_charge_nc"] * 2 / 3, abs=1e-3)
    assert json.loads((killed / "cellenv_result.json").read_text())["error"].startswith("INTERRUPTED")
    assert (killed / "events.jsonl").read_text().count('"trial"') == 2
    assert unfinished_runs(killed.parent) == []


def test_a_last_line_cut_short_is_dropped(killed):
    whole = (killed / "audit.jsonl").read_bytes()
    (killed / "audit.jsonl").write_bytes(whole + b'{"seq": 6, "pre')
    recover_run(killed)
    read(killed)
    assert (killed / "audit.jsonl").read_bytes() == whole


def test_a_run_that_is_still_going_is_not_recovered(tmp_path):
    seen = []

    def during():
        [out] = unfinished_runs(tmp_path)
        with pytest.raises(RunInProgress):
            recover_run(out)
        seen.append(out)
        return False
    job, man, _ = run(tmp_path, SimDevice, should_stop=during)
    assert seen and job.state is JobState.COMPLETED and man["state"] == "COMPLETED"


def test_a_job_is_never_run_twice_into_one_folder(tmp_path):
    r = LocalRunner(On(SimDevice), str(tmp_path))
    job = r.submit(SR, channels=[27], trials=2, baseline_s=0)
    r.run_one(job)
    before = (Path(job.output_dir) / "audit.jsonl").read_bytes()
    with pytest.raises(FileExistsError):
        r.run_one(job)
    assert (Path(job.output_dir) / "audit.jsonl").read_bytes() == before


# ---------- the command line ----------

def test_cli_recover(killed, capsys):
    root = str(killed.parent)
    assert main(["recover", "--out", root]) == 0
    assert "1 pulses unconfirmed" in capsys.readouterr().out
    assert main(["show", str(killed)]) == 0
    assert "UNCONFIRMED" in capsys.readouterr().out
    assert main(["recover", "--out", root]) == 0
    assert "no unfinished runs" in capsys.readouterr().out


def test_cli_daily_cap_holds_from_one_run_to_the_next(tmp_path, capsys):
    policy = tmp_path / "p.json"
    policy.write_text(json.dumps({**Policy(id="lab").to_dict(), "max_charge_per_culture_day_nc": 1.0}))
    argv = ["run", "stim_response", "-P", "channels=[27]", "-P", "trials=1", "-P", "baseline_s=0", "--seed", "1",
            "--policy", str(policy), "--out", str(tmp_path / "runs"), "--culture"]      # 0.6 nC a run
    assert main([*argv, "C-1"]) == 0
    assert main([*argv, "C-1"]) != 0
    assert "CULTURE_BUDGET" in capsys.readouterr().err
    assert main([*argv, "C-2"]) == 0
    assert main([*argv, "unassigned"]) == 0 and "no --culture was named" in capsys.readouterr().err


def test_cli_refuses_health_given_as_a_percentage(tmp_path, capsys):
    assert main(["run", "baseline", "--health", "50", "--out", str(tmp_path)]) == 2
    assert "between 0 and 1" in capsys.readouterr().err
    assert os.listdir(tmp_path) == []


def test_the_manifest_says_how_many_channels_the_device_had(tmp_path):
    """Not every adapter's info() mentions it, and the share of an array that is alive needs it."""
    class Quiet(SimDevice):
        def __init__(self, **kw):
            super().__init__(**{**kw, "layout": "probe-32"})

        def info(self) -> dict:
            return {"backend": "quiet"}          # an adapter that says nothing about its array

    r = LocalRunner(On(Quiet), str(tmp_path))
    job = r.submit(REGISTRY["baseline"], duration_s=0.2, baseline_s=0)
    r.run_one(job)
    manifest = json.loads((Path(job.output_dir) / "manifest.json").read_text())
    assert manifest["device"] == {"backend": "quiet", "channel_count": 32}


def test_an_adapter_whose_info_is_not_a_dict_still_finishes(tmp_path):
    """How an adapter describes itself must not fail a run that measured fine."""
    class Odd(SimDevice):
        def __init__(self, **kw):
            super().__init__(**{**kw, "layout": "probe-32"})

        def info(self):
            return None                          # and a string, and a list, are the same kind of answer

    r = LocalRunner(On(Odd), str(tmp_path))
    job = r.submit(REGISTRY["baseline"], duration_s=0.2, baseline_s=0)
    r.run_one(job)
    assert (job.state.value, job.error) == ("COMPLETED", None)
    manifest = json.loads((Path(job.output_dir) / "manifest.json").read_text())
    assert manifest["device"] == {"channel_count": 32}       # nothing said, but the array size is kept


def test_an_adapter_whose_channel_count_is_a_numpy_integer_runs(tmp_path):
    """An adapter built on arrays has one, and a policy built from it has to be writable as JSON."""
    class Numpy32(SimDevice):
        def __init__(self, **kw):
            super().__init__(**{**kw, "layout": "probe-32"})
            self.channel_count = np.int64(32)     # fewer than the policy's 64, so it narrows the policy

    r = LocalRunner(On(Numpy32), str(tmp_path))
    job = r.submit(REGISTRY["baseline"], duration_s=0.2, baseline_s=0)
    r.run_one(job)
    assert (job.state.value, job.error) == ("COMPLETED", None)
    policy = json.loads((Path(job.output_dir) / "policy.json").read_text())
    assert policy["channel_count"] == 32 and policy["id"].endswith("&device-32ch")


def test_an_adapter_whose_firmware_is_a_numpy_array_finishes_its_run(tmp_path):
    """An array of more than one number cannot be asked for its `item()`, so the package could not be
    written at all: the run measured fine, wrote nothing and sat in RUNNING."""
    import numpy as np

    class Arrayish(SimDevice):
        def info(self):
            return {**super().info(), "firmware": np.array([1, 2])}

    r = LocalRunner(On(Arrayish), str(tmp_path))
    job = r.submit(REGISTRY["baseline"], duration_s=0.2, baseline_s=0.0)
    r.run_one(job)

    assert job.state == JobState.COMPLETED, job.error
    manifest = json.loads((Path(job.output_dir) / "manifest.json").read_text())
    assert manifest["device"]["firmware"] == [1, 2]
