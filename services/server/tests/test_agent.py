"""End to end over a real socket: lab server <-> device agent (proto/v1)."""
import socket
import threading
import time
import uuid
from pathlib import Path

import httpx
import pytest
import uvicorn

from mosa_protocol.agent import Agent, AgentConfig
from mosa_protocol.limits import default_limits
from mosa_server.core.config import Settings
from mosa_server.main import create_app

ROOT = Path(__file__).resolve().parents[3]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def server(tmp_path):
    port = free_port()
    s = Settings(data_dir=tmp_path / "data", policy_file=ROOT / "examples/policies/lab-policy.example.json",
                 log_format="text", port=port, heartbeat_s=0.5, rest_s_hardware=0)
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


def start_agent(url, token, tmp_path, policy=None):
    cfg = AgentConfig(gateway=url, token=token, backend="sim", device_kind="cl1",
                      device_policy=policy or default_limits("cl1"), work_dir=tmp_path / "agent", device_options={"seed": 1})
    agent = Agent(cfg)
    threading.Thread(target=agent.run_forever, daemon=True).start()
    return agent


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
    c.post("/api/v1/cultures", json={"label": "C-07", "device": "CL1-A"})
    agent = start_agent(server, dev["token"], tmp_path)
    try:
        wait_for(lambda: c.get("/api/v1/devices").json()[1]["status"] == "online")
        body = {"template": "stim_response", "device": "CL1-A", "culture": "C-07",
                "params": {"channels": [27, 28], "trials": 4, "baseline_s": 1}}
        job = c.post("/api/v1/jobs", json=body, headers={"Idempotency-Key": uuid.uuid4().hex}).json()
        assert job["state"] == "QUEUED", job
        done = wait_for(lambda: (j := c.get(f"/api/v1/jobs/{job['id']}").json())["state"] in ("COMPLETED", "FAILED") and j)
        assert done["state"] == "COMPLETED", done["error"]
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
    from mosa_envelope import Policy
    strict = default_limits("cl1").intersect(Policy(id="strict", max_amplitude_ua=1.0))
    # the agent reports its limits in hello; keep the server's copy looser to prove the agent checks again
    agent = start_agent(server, dev["token"], tmp_path, policy=strict)
    try:
        wait_for(lambda: c.get("/api/v1/devices").json()[1]["status"] == "online")
        from mosa_server.db import Database
        db = Database(tmp_path / "data" / "mosa.db")
        db.update("devices", "name", "CL1-B", limits=default_limits("cl1").to_dict())
        db.close()
        body = {"template": "stim_response", "device": "CL1-B", "culture": "C-11",
                "params": {"channels": [27], "trials": 3, "amplitude_ua": 2.0, "baseline_s": 0}}
        job = c.post("/api/v1/jobs", json=body, headers={"Idempotency-Key": uuid.uuid4().hex}).json()
        assert job["state"] == "QUEUED"
        done = wait_for(lambda: (j := c.get(f"/api/v1/jobs/{job['id']}").json())["state"] not in ("QUEUED", "ASSIGNED") and j)
        assert done["state"] == "REJECTED" and done["code"] == "SAFETY_ENVELOPE"
        stages = [(a["stage"], a["decision"]) for a in c.get("/api/v1/audit", params={"job": job["id"]}).json()["items"]]
        assert ("admit", "deny") in stages
    finally:
        agent.stop()


def test_unknown_device_token_is_refused(server, tmp_path):
    agent = start_agent(server, "mosd_wrong", tmp_path)
    time.sleep(1.0)
    assert agent.device_id is None
    agent.stop()
