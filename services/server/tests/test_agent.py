"""End to end over a real socket: lab server <-> device agent (proto/v1)."""
import socket
import threading
import time
import uuid
from pathlib import Path

import httpx
import pytest
import uvicorn

from cellenv_protocol import gateway_key_id
from cellenv_protocol.agent import Agent, AgentConfig
from cellenv_protocol.limits import default_limits
from cellenv_server.core.config import Settings
from cellenv_server.main import create_app

ROOT = Path(__file__).resolve().parents[3]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def server(tmp_path, request):
    port = free_port()
    s = Settings(data_dir=tmp_path / "data", policy_file=ROOT / "examples/policies/lab-policy.example.json",
                 log_format="text", port=port, heartbeat_s=0.5, rest_s_hardware=0,
                 # These are about the agent protocol, not about what a lab may run: a hardware device
                 # here has no validation record, and one test in this file is about that refusal.
                 require_validation=False,
                 **getattr(request, "param", {}))
    srv = uvicorn.Server(uvicorn.Config(create_app(s), host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            if httpx.get(f"{url}/api/v1/health").status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.05)
    yield url
    srv.should_exit = True
    t.join(10)


def start_agent(url, token, tmp_path, policy=None, **kw):
    cfg = AgentConfig(gateway=url, token=token, backend="sim", device_kind="cl1",
                      device_policy=policy or default_limits("cl1"), work_dir=tmp_path / "agent", device_options={"seed": 1}, **kw)
    agent = Agent(cfg)
    threading.Thread(target=agent.run_forever, daemon=True).start()
    return agent


# Submitting a job wakes the scheduler (JobService.kick) before the handler reads the row back for its
# response, so with an agent already online the job can be assigned, run and finished before the caller
# sees it: on a loaded runner a submit response has come back COMPLETED. The state in that response is
# therefore not something to assert on. 202 says the submission was accepted, and the end state asserted
# below says the rest -- a job cannot reach COMPLETED, or a denial at the admit stage, without having
# passed preflight. Where no agent is online there is no race, and QUEUED is asserted directly.


def wait_for(fn, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.1)
    raise AssertionError("timed out")


def test_agent_runs_a_job_and_uploads_a_verified_result(server, tmp_path):
    c = httpx.Client(base_url=server)
    dev = c.post("/api/v1/devices", json={"name": "CL1-A", "kind": "cl1"}).json()
    c.post("/api/v1/cultures", json={"label": "C-07", "device": "CL1-A", "species": "human"})
    agent = start_agent(server, dev["token"], tmp_path)
    try:
        wait_for(lambda: c.get("/api/v1/devices").json()[1]["status"] == "online")
        body = {"template": "stim_response", "device": "CL1-A", "culture": "C-07",
                "params": {"channels": [27, 28], "trials": 4, "baseline_s": 1}}
        r = c.post("/api/v1/jobs", json=body, headers={"Idempotency-Key": uuid.uuid4().hex})
        assert r.status_code == 202, r.text
        job = r.json()
        done = wait_for(lambda: (j := c.get(f"/api/v1/jobs/{job['id']}").json())["state"] in ("COMPLETED", "FAILED") and j)
        assert done["state"] == "COMPLETED", done["error"]
        assert done["manifest"]["culture"]["species"]["id"] == "NCBITaxon:9606"      # it went to the agent and came back
        assert done["simulated"] and done["device_name"] == "CL1-A"   # sim backend behind a cl1 agent
        res = c.get(f"/api/v1/jobs/{job['id']}/results").json()
        assert res["job_chain"]["ok"] and res["job_chain"]["allowed"] == 4
        assert [a["stage"] for a in res["audit"]] == ["preflight", "assign", "admit", "result"]
        assert any(e["kind"] == "progress" for e in c.get(f"/api/v1/jobs/{job['id']}").json()["events"])
        assert c.get("/api/v1/audit/verify").json()["ok"]
        # the agent's outbox is empty once the gateway confirmed receipt
        wait_for(lambda: not list((tmp_path / "agent" / "outbox").glob("*")))
    finally:
        agent.stop()


def test_agent_own_check_is_final(server, tmp_path):
    """The lab policy allows 2.5 uA, but this device's own limit is 1.0 uA: the agent refuses."""
    c = httpx.Client(base_url=server)
    dev = c.post("/api/v1/devices", json={"name": "CL1-B", "kind": "cl1"}).json()
    c.post("/api/v1/cultures", json={"label": "C-11", "device": "CL1-B"})
    from cellenv_envelope import Policy
    strict = default_limits("cl1").intersect(Policy(id="strict", max_amplitude_ua=1.0))
    # the agent reports its limits in hello; keep the server's copy looser to prove the agent checks again
    agent = start_agent(server, dev["token"], tmp_path, policy=strict)
    try:
        wait_for(lambda: c.get("/api/v1/devices").json()[1]["status"] == "online")
        from cellenv_server.db import Database
        db = Database(tmp_path / "data" / "cellenv.db")
        db.update("devices", "name", "CL1-B", limits=default_limits("cl1").to_dict())
        db.close()
        body = {"template": "stim_response", "device": "CL1-B", "culture": "C-11",
                "params": {"channels": [27], "trials": 3, "amplitude_ua": 2.0, "baseline_s": 0}}
        r = c.post("/api/v1/jobs", json=body, headers={"Idempotency-Key": uuid.uuid4().hex})
        assert r.status_code == 202, r.text
        job = r.json()
        done = wait_for(lambda: (j := c.get(f"/api/v1/jobs/{job['id']}").json())["state"]
                        not in ("QUEUED", "ASSIGNED") and j)
        assert done["state"] == "REJECTED" and done["code"] == "HW_REJECTED" and "SAFETY_ENVELOPE" in done["error"]
        stages = [(a["stage"], a["decision"]) for a in c.get("/api/v1/audit", params={"job": job["id"]}).json()["items"]]
        assert ("admit", "deny") in stages
    finally:
        agent.stop()


def test_unknown_device_token_is_refused(server, tmp_path):
    agent = start_agent(server, "mosd_wrong", tmp_path)
    time.sleep(1.0)
    assert agent.device_id is None
    agent.stop()


# ---------------- failure paths ----------------
def _queued_on_offline_agent(server):
    c = httpx.Client(base_url=server)
    c.post("/api/v1/devices", json={"name": "CL1-B", "kind": "cl1"})
    c.post("/api/v1/cultures", json={"label": "C-09", "device": "CL1-B"})
    body = {"template": "stim_response", "device": "CL1-B", "culture": "C-09",
            "params": {"channels": [27, 28], "trials": 4, "baseline_s": 1}}
    return c, c.post("/api/v1/jobs", json=body, headers={"Idempotency-Key": uuid.uuid4().hex}).json()


def test_offline_device_gets_no_work(server):
    """Heartbeat missing -> no new assignment; the job waits in the queue instead of failing."""
    c, job = _queued_on_offline_agent(server)
    time.sleep(1.5)
    j = c.get(f"/api/v1/jobs/{job['id']}").json()
    assert j["state"] == "QUEUED" and j["assigned_at"] is None
    assert c.get("/api/v1/devices").json()[1]["status"] != "online"


def test_a_job_waits_until_its_agent_has_that_template_version(tmp_path):
    """Assigned to an agent with another version, it would run a different protocol under the same name."""
    from fastapi.testclient import TestClient
    with TestClient(create_app(Settings(data_dir=tmp_path / "data", log_format="text",
                                       require_validation=False))) as c:
        dev = c.post("/api/v1/devices", json={"name": "CL1-D", "kind": "cl1"}).json()
        c.post("/api/v1/cultures", json={"label": "C-11", "device": "CL1-D"})
        body = {"template": "stim_response", "device": "CL1-D", "culture": "C-11",
                "params": {"channels": [27], "trials": 2, "baseline_s": 0}}
        job = c.post("/api/v1/jobs", json=body, headers={"Idempotency-Key": uuid.uuid4().hex}).json()
        lab, sent = c.app.state.lab, []
        lab.jobs.send_to_agent = lambda device, msg: sent.append((device, msg["template"], msg["version"])) or True
        schedule = lab.jobs.schedule_once
        lab.jobs.schedule_once = lambda: None            # the server's own pass stays out of the way
        lab.jobs.inv.connected.add(dev["id"])
        want = job["template_version"]

        def assigned_with(templates):
            lab.db.update("devices", "id", dev["id"], last_seen=time.time(), templates=templates)
            schedule()
            return c.get(f"/api/v1/jobs/{job['id']}").json()["state"]

        assert assigned_with({}) == "QUEUED"
        assert assigned_with({"stim_response": want + ".other"}) == "QUEUED"
        assert sent == []
        assert assigned_with({"stim_response": want}) == "ASSIGNED"
        assert sent == [(dev["id"], "stim_response", want)]


def test_silent_agent_fails_the_run_as_agent_lost_without_retry(tmp_path):
    """A RUNNING job whose agent stays silent past agent_lost_after_s ends FAILED (AGENT_LOST), never re-queued."""
    from fastapi.testclient import TestClient
    s = Settings(data_dir=tmp_path / "data", log_format="text", agent_lost_after_s=0.2,
                 unreachable_after_s=0.1, require_validation=False)
    with TestClient(create_app(s)) as c:
        dev = c.post("/api/v1/devices", json={"name": "CL1-C", "kind": "cl1"}).json()
        c.post("/api/v1/cultures", json={"label": "C-10", "device": "CL1-C"})
        body = {"template": "stim_response", "device": "CL1-C", "culture": "C-10",
                "params": {"channels": [27, 28], "trials": 4, "baseline_s": 1}}
        job = c.post("/api/v1/jobs", json=body, headers={"Idempotency-Key": uuid.uuid4().hex}).json()
        lab = c.app.state.lab
        past = time.time() - 5
        lab.db.update("jobs", "id", job["id"], state="RUNNING", assigned_at=past, started_at=past, lease_until=past + 60)
        lab.db.update("devices", "id", dev["id"], last_seen=past)
        lab.jobs.watchdog()
        j = c.get(f"/api/v1/jobs/{job['id']}").json()
        assert j["state"] == "FAILED" and j["code"] == "AGENT_LOST"
        lab.jobs.watchdog()
        assert c.get(f"/api/v1/jobs/{job['id']}").json()["state"] == "FAILED"      # stays failed, no retry
        assert any(a["code"] == "AGENT_LOST" for a in c.get(f"/api/v1/audit?job={job['id']}").json()["items"])


@pytest.mark.parametrize("server", [{"audit_key": "lab", "audit_verify_keys": ["agent"]}], indirect=True)
def test_an_agent_that_signs_with_its_own_key_is_checked_with_it(server, tmp_path):
    c = httpx.Client(base_url=server)
    dev = c.post("/api/v1/devices", json={"name": "CL1-A", "kind": "cl1"}).json()
    c.post("/api/v1/cultures", json={"label": "C-07", "device": "CL1-A"})
    agent = start_agent(server, dev["token"], tmp_path, audit_key=b"agent")
    try:
        r = c.post("/api/v1/jobs", headers={"Idempotency-Key": uuid.uuid4().hex},
                   json={"template": "stim_response", "device": "CL1-A", "culture": "C-07",
                         "params": {"channels": [27], "trials": 3, "baseline_s": 1}})
        jid = r.json()["id"]
        job = wait_for(lambda: (j := c.get(f"/api/v1/jobs/{jid}").json())["state"] in ("COMPLETED", "FAILED") and j)
        assert job["state"] == "COMPLETED", job["error"]
        v = c.get(f"/api/v1/audit/jobs/{jid}/verify").json()
        assert v["ok"] and v["signed"]
    finally:
        agent.stop()


@pytest.mark.parametrize("server", [{"audit_key": "lab"}], indirect=True)
def test_an_agent_whose_signatures_cannot_be_checked_gets_no_work(server, tmp_path, caplog):
    c = httpx.Client(base_url=server)
    dev = c.post("/api/v1/devices", json={"name": "CL1-A", "kind": "cl1"}).json()
    c.post("/api/v1/cultures", json={"label": "C-07", "device": "CL1-A"})
    agent = start_agent(server, dev["token"], tmp_path, audit_key=b"nobody told the server")
    try:
        wait_for(lambda: "CELLENV_AUDIT_VERIFY_KEYS" in caplog.text)          # the agent's own log says what to do
        r = c.post("/api/v1/jobs", headers={"Idempotency-Key": uuid.uuid4().hex},
                   json={"template": "stim_response", "device": "CL1-A", "culture": "C-07",
                         "params": {"channels": [27], "trials": 3, "baseline_s": 1}})
        time.sleep(1)
        job = c.get(f"/api/v1/jobs/{r.json()['id']}").json()
        assert job["state"] == "QUEUED" and not list((tmp_path / "agent").rglob("audit.jsonl"))
    finally:
        agent.stop()


@pytest.mark.parametrize("server", [{"gateway_key": "lab-gateway-key"}], indirect=True)
def test_an_agent_given_the_gateway_key_runs_what_the_gateway_signed(server, tmp_path):
    c = httpx.Client(base_url=server)
    dev = c.post("/api/v1/devices", json={"name": "CL1-A", "kind": "cl1"}).json()
    c.post("/api/v1/cultures", json={"label": "C-07", "device": "CL1-A"})
    agent = start_agent(server, dev["token"], tmp_path, gateway_keys=[b"lab-gateway-key"])
    try:
        wait_for(lambda: c.get("/api/v1/devices").json()[1]["status"] == "online")
        r = c.post("/api/v1/jobs", headers={"Idempotency-Key": uuid.uuid4().hex},
                   json={"template": "stim_response", "device": "CL1-A", "culture": "C-07",
                         "params": {"channels": [27], "trials": 3, "baseline_s": 1}})
        jid = r.json()["id"]
        job = wait_for(lambda: (j := c.get(f"/api/v1/jobs/{jid}").json())["state"] in ("COMPLETED", "FAILED") and j)
        assert job["state"] == "COMPLETED", job["error"]
        env = c.get("/api/v1/environment").json()
        assert env["gateway_key_id"] == gateway_key_id(b"lab-gateway-key")      # the operator can compare the two
    finally:
        agent.stop()


@pytest.mark.parametrize("server", [{"gateway_key": "lab-gateway-key"}], indirect=True)
def test_an_agent_holding_another_gateway_key_turns_every_assignment_down(server, tmp_path):
    """The run ends as refused rather than waiting out its lease, and the culture is never stimulated."""
    c = httpx.Client(base_url=server)
    dev = c.post("/api/v1/devices", json={"name": "CL1-A", "kind": "cl1"}).json()
    c.post("/api/v1/cultures", json={"label": "C-07", "device": "CL1-A"})
    agent = start_agent(server, dev["token"], tmp_path, gateway_keys=[b"someone-elses-key"])
    try:
        wait_for(lambda: c.get("/api/v1/devices").json()[1]["status"] == "online")
        r = c.post("/api/v1/jobs", headers={"Idempotency-Key": uuid.uuid4().hex},
                   json={"template": "stim_response", "device": "CL1-A", "culture": "C-07",
                         "params": {"channels": [27], "trials": 3, "baseline_s": 1}})
        jid = r.json()["id"]
        job = wait_for(lambda: (j := c.get(f"/api/v1/jobs/{jid}").json())["state"] in ("REJECTED", "COMPLETED") and j)
        assert job["state"] == "REJECTED" and job["code"] == "SIGNATURE_INVALID", job["error"]
        assert job["error"].startswith("SIGNATURE_INVALID: assign: signed with key")
        assert not list((tmp_path / "agent").rglob("stim_ledger.jsonl"))
    finally:
        agent.stop()


def test_an_agent_that_wants_signed_assignments_is_refused_by_a_gateway_that_cannot_sign(server, tmp_path, caplog):
    """Refused at the handshake, not after a culture has been set up for a run it would turn down."""
    c = httpx.Client(base_url=server)
    dev = c.post("/api/v1/devices", json={"name": "CL1-A", "kind": "cl1"}).json()
    c.post("/api/v1/cultures", json={"label": "C-07", "device": "CL1-A"})
    agent = start_agent(server, dev["token"], tmp_path, gateway_keys=[b"lab-gateway-key"])
    try:
        wait_for(lambda: "CELLENV_GATEWAY_KEY" in caplog.text)         # the agent's own log says what to do
        r = c.post("/api/v1/jobs", headers={"Idempotency-Key": uuid.uuid4().hex},
                   json={"template": "stim_response", "device": "CL1-A", "culture": "C-07",
                         "params": {"channels": [27], "trials": 3, "baseline_s": 1}})
        time.sleep(1)
        assert c.get(f"/api/v1/jobs/{r.json()['id']}").json()["state"] == "QUEUED"
    finally:
        agent.stop()
