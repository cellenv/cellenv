"""An agent that restarts reports what it was doing, and never runs an assignment twice."""
import json
import tarfile
import threading
import time

import pytest

from cellenv import LocalRunner
from cellenv.envelope import Policy
from cellenv.isolation import load_isolated_file
from cellenv.templates import REGISTRY
from cellenv_protocol.agent import Agent, AgentConfig


@pytest.fixture
def agent(tmp_path):
    a = Agent(AgentConfig(gateway="http://127.0.0.1:9", token="mosd_test", work_dir=tmp_path))
    a.sent = []
    a.send = lambda msg: a.sent.append(msg) or True
    return a


def assign(run_id="r1", **over):
    return {"type": "assign", "run_id": run_id, "job_id": run_id, "template": "stim_response",
            "version": REGISTRY["stim_response"].version, "params": {"channels": [27], "trials": 3, "baseline_s": 0},
            "culture_id": "C-1", "health": 1.0, "policy": Policy().to_dict(), "lease_until": time.time() + 60, **over}


def cut_off(agent, run_id="r1"):
    """The folder of a run whose process died after its second pulse."""
    r = LocalRunner(agent.backend, str(agent.runs_dir))
    job = r.submit(REGISTRY["stim_response"], channels=[27], trials=3, baseline_s=0)
    job.id = run_id
    r.run_one(job)
    out = agent.runs_dir / f"stim_response-{run_id}"
    (out / "manifest.json").rename(out / "run.json")
    (out / "audit.jsonl").write_text("".join((out / "audit.jsonl").read_text().splitlines(True)[:4]))
    return out


def test_a_run_cut_off_by_a_restart_is_reported(agent):
    out = cut_off(agent)
    agent.recover()
    rec = json.loads((agent.outbox / "r1.json").read_text())
    assert rec["state"] == "FAILED" and rec["error"].startswith("INTERRUPTED")
    assert rec["manifest"]["safety"]["unconfirmed"] == 1
    with tarfile.open(agent.outbox / "r1.tar.gz") as tar:
        assert {"manifest.json", "audit.jsonl"} <= set(tar.getnames())
    assert not out.exists()
    agent._flush_outbox()
    assert agent.sent[-1]["type"] == "artifact_ready" and agent.sent[-1]["run_id"] == "r1"


def test_one_damaged_folder_does_not_stop_the_others(agent):
    (cut_off(agent, "bad") / "run.json").write_text("{")
    cut_off(agent, "good")
    agent.recover()
    assert (agent.outbox / "good.json").exists() and (agent.runs_dir / "stim_response-bad").exists()


def test_a_finished_run_that_was_not_packed_is_sent(agent):
    out = cut_off(agent)
    (out / "run.json").rename(out / "manifest.json")
    agent.recover()
    assert json.loads((agent.outbox / "r1.json").read_text())["state"] == "COMPLETED"


def test_an_assignment_that_comes_again_is_answered_and_not_run(agent, monkeypatch):
    agent._run(assign())
    assert (agent.outbox / "r1.json").exists()
    agent.sent.clear()
    monkeypatch.setattr(agent, "_run", lambda a: pytest.fail("ran twice"))
    agent._handle(assign())
    assert [m["type"] for m in agent.sent] == ["artifact_ready"]


def test_a_second_assignment_cannot_slip_in_before_the_first_starts(agent, monkeypatch):
    started, go = [], threading.Event()
    monkeypatch.setattr(agent, "_run", lambda a: (started.append(a["run_id"]), go.wait(5)))
    agent._handle(assign("r1"))
    agent._handle(assign("r2"))
    agent._handle(assign("r1"))
    go.set()
    assert started == ["r1"]
    assert [(m["type"], m["run_id"]) for m in agent.sent] == [("reject", "r2"), ("ack", "r1")]


def test_a_refused_assignment_leaves_the_agent_free(agent):
    agent._current = {"run_id": "r1", "cancel": threading.Event(), "lease_until": 0}
    agent._run(assign(health=50))
    assert agent.sent[-1]["code"] == "SPEC_INVALID" and agent._current is None


# ---------- templates in a process of their own ----------

def test_the_agent_isolates_templates_unless_told_not_to(agent):
    agent._run(assign("r1"))
    agent.cfg.isolate = False
    agent._run(assign("r2"))
    got = [json.loads((agent.outbox / f"{r}.json").read_text()) for r in ("r1", "r2")]
    assert [g["manifest"]["safety"]["isolated"] for g in got] == [True, False]
    assert [g["state"] for g in got] == ["COMPLETED", "COMPLETED"]


def test_a_cancel_reaches_a_template_that_is_not_calling_anything(agent, tmp_path, monkeypatch):
    (tmp_path / "stuck.py").write_text(
        "import time\nfrom cellenv import Template, TemplateConfig\n"
        "class Stuck(Template):\n    id = 'stuck'\n    Config = TemplateConfig\n"
        "    def run(self, ctx):\n        ctx.emit('here')\n        time.sleep(60)\n")
    [stuck] = load_isolated_file(tmp_path / "stuck.py")
    monkeypatch.setitem(REGISTRY, "stuck", stuck)
    monkeypatch.setattr(agent, "send", lambda m: m["type"] == "progress" and agent._current["cancel"].set())
    started = time.monotonic()
    agent._run(assign(template="stuck", version=stuck.version, params={"baseline_s": 0}))
    assert json.loads((agent.outbox / "r1.json").read_text())["state"] == "CANCELLED"
    assert time.monotonic() - started < 20


# ---------- what is in the dish ----------

@pytest.mark.parametrize("sent,recorded", [
    ({"species": {"name": "Homo sapiens", "id": "NCBITaxon:9606"}, "from_a_newer_gateway": 1},
     {"id": "C-1", "species": {"name": "Homo sapiens", "id": "NCBITaxon:9606"}}),
    (None, None),
    ({"species": {"name": "x", "id": "nonsense"}}, None),
    ("nonsense", None),
])
def test_a_culture_description_is_recorded_or_left_out_and_never_stops_a_run(agent, sent, recorded):
    agent._run(assign("r1", **({} if sent is None else {"culture": sent})))
    got = json.loads((agent.outbox / "r1.json").read_text())
    assert got["state"] == "COMPLETED" and got["manifest"].get("culture") == recorded
