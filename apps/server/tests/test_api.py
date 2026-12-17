import pathlib

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from mosa_server.core.config import Settings
from mosa_server.main import create_app

ROOT = pathlib.Path(__file__).resolve().parents[3]
POLICY = ROOT / "examples/policies/lab-policy.example.json"
STIM = {"template": "stim_response", "params": {"channels": [27, 28], "trials": 5, "baseline_s": 1}}


def make_client(tmp_path, **kw):
    return TestClient(create_app(Settings(data_dir=tmp_path, log_format="text", **kw)))


@pytest.fixture
def client(tmp_path):
    with make_client(tmp_path) as c:
        yield c


def runs(c):
    return c.app.state.runs


def test_health_ready_and_templates(client):
    assert client.get("/api/v1/health").json()["status"] == "ok"
    ready = client.get("/api/v1/ready").json()
    assert ready["ready"] and ready["schema_version"] >= 1
    assert "stim_response" in [t["id"] for t in client.get("/api/v1/templates").json()]
    assert client.get("/api/v1/templates/nope").status_code == 404


def test_job_runs_to_completion_with_intact_audit(client):
    r = client.post("/api/v1/jobs", json=STIM)
    assert r.status_code == 201 and r.headers["x-request-id"]
    job_id = r.json()["id"]
    runs(client).wait_idle()
    job = client.get(f"/api/v1/jobs/{job_id}").json()
    assert job["state"] == "COMPLETED", job["error"]
    assert client.get(f"/api/v1/jobs/{job_id}/manifest").json()["format"] == "mosa-result/1"
    assert client.get(f"/api/v1/audit/{job_id}/verify").json()["intact"] is True


def test_invalid_params_are_rejected_not_queued(client):
    r = client.post("/api/v1/jobs", json={"template": "stim_response", "params": {"channels": [1], "amplitude_ua": 9.0}})
    assert r.json()["state"] == "REJECTED" and r.json()["error"].startswith("SPEC_INVALID")


def test_lab_policy_rejects_at_submit(tmp_path):
    with make_client(tmp_path, policy_file=POLICY) as c:
        assert c.get("/api/v1/policy").json()["source"].endswith("lab-policy.example.json")
        r = c.post("/api/v1/jobs", json={"template": "stim_response",
                                         "params": {"channels": [7], "trials": 3, "baseline_s": 0}})  # 7 is blocked
        assert r.json()["state"] == "REJECTED" and "SAFETY_ENVELOPE" in r.json()["error"]


def test_jobs_survive_restart(tmp_path):
    with make_client(tmp_path) as c:
        job_id = c.post("/api/v1/jobs", json=STIM).json()["id"]
        runs(c).wait_idle()
    with make_client(tmp_path) as c:   # new process, same data_dir
        assert c.get(f"/api/v1/jobs/{job_id}").json()["state"] == "COMPLETED"
        assert c.get(f"/api/v1/audit/{job_id}/verify").json()["intact"] is True


def test_running_job_is_marked_interrupted_and_queued_job_resumes(tmp_path):
    from mosa_server.services.store import JobStore
    store = JobStore(tmp_path / "mosa.db")
    base = dict(template="stim_response", template_version="1.0.0", error=None, output_dir=None, summary=None)
    store.upsert(id="was-running", params=STIM["params"], state="RUNNING", **base)
    store.upsert(id="was-queued", params=STIM["params"], state="QUEUED", **base)
    store.close()
    with make_client(tmp_path) as c:
        runs(c).wait_idle()
        assert c.get("/api/v1/jobs/was-running").json()["error"].startswith("INTERRUPTED")
        assert c.get("/api/v1/jobs/was-queued").json()["state"] == "COMPLETED"


def test_token_required_when_set(tmp_path):
    with make_client(tmp_path, api_token="s3cret") as c:
        assert c.get("/api/v1/health").status_code == 200          # probes stay open
        assert c.get("/api/v1/jobs").status_code == 401
        assert c.get("/api/v1/jobs", headers={"Authorization": "Bearer s3cret"}).status_code == 200


def test_exposed_host_without_token_refuses_to_start(tmp_path):
    with pytest.raises(ValidationError):
        Settings(data_dir=tmp_path, host="0.0.0.0")


def test_signed_audit_verifies_only_with_key(tmp_path):
    with make_client(tmp_path, audit_key="k1") as c:
        job_id = c.post("/api/v1/jobs", json=STIM).json()["id"]
        runs(c).wait_idle()
        assert c.get(f"/api/v1/audit/{job_id}/verify").json()["intact"] is True
    with make_client(tmp_path, audit_key="wrong") as c:
        assert c.get(f"/api/v1/audit/{job_id}/verify").json()["intact"] is False
