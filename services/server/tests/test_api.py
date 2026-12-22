import json
import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from cellenv_server.core.config import Settings
from cellenv_server.main import create_app

ROOT = Path(__file__).resolve().parents[3]
LAB_POLICY = ROOT / "examples/policies/lab-policy.example.json"   # 2.5 uA, blocks 0, 7, 56, 63


def settings(tmp_path, **kw) -> Settings:
    return Settings(data_dir=tmp_path / "data", policy_file=LAB_POLICY, log_format="text", **kw)


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(settings(tmp_path))) as c:
        yield c


def submit(c, body, headers=None, key=None):
    h = {"Idempotency-Key": key or uuid.uuid4().hex, **(headers or {})}
    return c.post("/api/v1/jobs", json=body, headers=h)


def wait(c, job_id, states=("COMPLETED", "FAILED", "REJECTED", "CANCELLED"), timeout=30, headers=None):
    end = time.time() + timeout
    while time.time() < end:
        job = c.get(f"/api/v1/jobs/{job_id}", headers=headers).json()
        if job["state"] in states:
            return job
        time.sleep(0.05)
    raise AssertionError(f"job {job_id} stuck in {job['state']}")


SR = {"template": "stim_response", "params": {"channels": [27, 28], "trials": 5, "baseline_s": 1}}


# ---------------- basics ----------------
def test_probes_me_and_catalog(client):
    assert client.get("/api/v1/health").json()["status"] == "ok"
    r = client.get("/api/v1/ready").json()
    assert r["ok"] and r["checks"]["lab_policy"]
    me = client.get("/api/v1/me").json()
    assert me["role"] == "admin" and "submit" in me["can"]
    cat = {t["id"]: t for t in client.get("/api/v1/templates").json()}
    assert set(cat) == {"baseline", "stim_response", "reservoir_features", "activity_clamp"}
    assert cat["stim_response"]["title"] and "params" in cat["stim_response"]
    devs = client.get("/api/v1/devices").json()
    assert devs[0]["name"] == "sim-01" and devs[0]["status"] == "online"


# ---------------- preflight ----------------
def test_validate_explains_each_check_with_its_source_and_a_fix(client):
    body = {"template": "stim_response", "params": {"channels": [7, 27], "amplitude_ua": 2.8, "trials": 5}}
    r = client.post("/api/v1/jobs:validate", json=body).json()
    assert not r["allowed"] and set(r["denied"]) == {"CHANNELS", "AMPLITUDE"}
    amp = next(c for c in r["checks"] if c["code"] == "AMPLITUDE")
    assert amp["limit"] == 2.5 and amp["source"] == ["lab"]
    assert r["fixes"]["AMPLITUDE"] == {"param": "amplitude_ua", "value": 2.5}
    assert r["fixes"]["CHANNELS"] == {"param": "channels", "value": [27]}
    assert [l["kind"] for l in r["layers"]] == ["device", "lab", "template"]
    ok = client.post("/api/v1/jobs:validate", json={**body, "params": {"channels": [27], "amplitude_ua": 2.5, "trials": 5}}).json()
    assert ok["allowed"] and ok["estimate"]["pulses"] == 5 and ok["queue"]["position"] == 1


def test_validate_reports_spec_errors(client):
    r = client.post("/api/v1/jobs:validate", json={"template": "stim_response", "params": {"channels": []}}).json()
    assert not r["allowed"] and r["denied"] == ["SPEC_INVALID"] and r["spec_errors"]


# ---------------- submit, run, results ----------------
def test_submit_needs_idempotency_key_and_is_idempotent(client):
    assert client.post("/api/v1/jobs", json=SR).status_code == 422
    a = submit(client, SR, key="same-key").json()
    b = submit(client, SR, key="same-key").json()
    assert a["id"] == b["id"]


def test_job_runs_to_completion_with_results_and_audit_trail(client):
    r = submit(client, SR)
    # Accepted. Submitting wakes the scheduler before the handler reads the row back for its response, so
    # the job may already be running, or finished, by the time the caller sees it. The state in the submit
    # response is not a promise; reaching COMPLETED below is.
    assert r.status_code == 202, r.text
    assert r.json()["id"]
    job = wait(client, r.json()["id"])
    assert job["state"] == "COMPLETED", job["error"]
    assert job["simulated"] and job["progress"]["done"] == 5
    res = client.get(f"/api/v1/jobs/{job['id']}/results").json()
    assert len(res["heat"]["values"]) == 64 and res["heat"]["stim_channels"] == [27, 28]
    assert len(res["trials"]) == 5 and res["job_chain"]["ok"] and res["job_chain"]["allowed"] == 5
    assert res["manifest"]["format"] == "cellenv-result/1"
    stages = [a["stage"] for a in res["audit"]]
    assert stages == ["preflight", "assign", "admit", "result"]
    assert client.get("/api/v1/audit/verify").json()["ok"]
    names = [f["name"] for f in res["manifest"]["files"]]
    assert client.get(f"/api/v1/jobs/{job['id']}/files/{names[0]}").status_code == 200
    assert client.get(f"/api/v1/jobs/{job['id']}/files/..%2Fcellenv.db").status_code == 404
    b = client.get(f"/api/v1/jobs/{job['id']}/bundle")
    assert b.status_code == 200 and "SIMULATED" in b.headers["content-disposition"]
    # a second run on the same culture finds the first for comparison
    second = wait(client, submit(client, SR).json()["id"])
    assert client.get(f"/api/v1/jobs/{second['id']}/results").json()["previous"]["id"] == job["id"]
    cul = client.get("/api/v1/cultures").json()[0]
    assert cul["health"] is not None and cul["history"]


def test_rejected_submission_is_recorded_with_reason(client):
    job = submit(client, {"template": "stim_response", "params": {"channels": [7], "trials": 3}}).json()
    assert job["state"] == "REJECTED" and job["code"] == "SAFETY_ENVELOPE" and "CHANNELS" in job["error"]
    audit = client.get("/api/v1/audit", params={"decision": "deny"}).json()
    assert audit["total"] == 1 and audit["items"][0]["code"] == "CHANNELS"
    ov = client.get("/api/v1/overview").json()
    assert ov["last_rejected"]["id"] == job["id"] and ov["rejected_today"] == {"CHANNELS": 1}


def test_cancel_running_job_keeps_partial_records(client):
    job = submit(client, {"template": "baseline", "params": {"duration_s": 600}}).json()
    wait(client, job["id"], states=("RUNNING",))
    time.sleep(0.2)
    assert client.post(f"/api/v1/jobs/{job['id']}:cancel", json={"reason": "test"}).json()["cancel_requested"]
    done = wait(client, job["id"])
    assert done["state"] == "CANCELLED"
    assert done["manifest"]["state"] == "CANCELLED"
    assert client.post(f"/api/v1/jobs/{job['id']}:cancel", json={}).status_code == 409


def test_events_stream_history_then_end(client):
    job = wait(client, submit(client, SR).json()["id"])
    with client.stream("GET", f"/api/v1/jobs/{job['id']}/events") as r:
        text = "".join(r.iter_text())
    kinds = [line.split(": ", 1)[1] for line in text.splitlines() if line.startswith("event: ")]
    assert kinds[0] == "state" and "progress" in kinds and kinds[-1] == "end"


# ---------------- people, roles, policy approval ----------------
def _users(c):
    out = {}
    for name, role in (("res", "researcher"), ("pi", "approver"), ("ops", "operator")):
        out[name] = {"Authorization": f"Bearer {c.post('/api/v1/users', json={'name': name, 'role': role}).json()['token']}"}
    return out


def test_policy_change_needs_a_second_person(client):
    u = _users(client)
    cur = client.get("/api/v1/policies").json()["active_lab"]
    body = {**cur["body"], "max_amplitude_ua": 2.0}
    p = client.post("/api/v1/policies", json={"scope": "lab", "body": body, "reason": "tighter for pilot"}, headers=u["pi"]).json()
    assert p["status"] == "pending" and p["version"] == "v2"
    diff = client.get(f"/api/v1/policies/{p['id']}").json()
    assert diff["changes"] == [{"field": "max_amplitude_ua", "before": 2.5, "after": 2.0}]
    assert client.post(f"/api/v1/policies/{p['id']}:approve", json={}, headers=u["pi"]).status_code == 403   # own change
    assert client.post(f"/api/v1/policies/{p['id']}:approve", json={}, headers=u["res"]).status_code == 403  # role
    ok = client.post(f"/api/v1/policies/{p['id']}:approve", json={"note": "ok"}).json()                     # admin
    assert ok["status"] == "approved"
    assert client.get("/api/v1/policies").json()["active_lab"]["id"] == p["id"]
    r = client.post("/api/v1/jobs:validate", json={"template": "stim_response", "params": {"channels": [27], "amplitude_ua": 2.2}}).json()
    assert r["denied"] == ["AMPLITUDE"]
    assert any(e["stage"] == "policy" for e in client.get("/api/v1/audit").json()["items"])


def test_project_layer_and_stack(client):
    cur = client.get("/api/v1/policies").json()["active_lab"]["body"]
    p = client.post("/api/v1/policies", json={"scope": "project:pong", "name": "Pong 파일럿",
                                              "body": {**cur, "max_width_us": 300, "max_channels_per_stim": 4},
                                              "reason": "pilot"}).json()
    u = _users(client)
    client.post(f"/api/v1/policies/{p['id']}:approve", json={}, headers=u["pi"])
    st = client.get("/api/v1/policies/stack", params={"project": "pong", "template": "stim_response"}).json()
    assert [l["kind"] for l in st["layers"]] == ["device", "lab", "project", "template"]
    rows = {r["item"]: r for r in st["rows"]}
    assert rows["max_width_us"]["effective"] == 300 and rows["max_width_us"]["source"] == ["project"]
    assert rows["max_amplitude_ua"]["source"] == ["lab", "project"]   # project copied the lab value


def test_roles_are_enforced(client):
    u = _users(client)
    assert submit(client, SR, headers=u["pi"]).status_code == 403                    # approvers do not submit
    assert client.post("/api/v1/cultures", json={"label": "C-01", "device": "sim-01"}, headers=u["res"]).status_code == 403
    c = client.post("/api/v1/cultures", json={"label": "C-01", "device": "sim-01"}, headers=u["ops"])
    assert c.status_code == 201
    assert client.patch(f"/api/v1/cultures/{c.json()['id']}", json={"status": "degraded"}, headers=u["ops"]).json()["status"] == "degraded"
    r = client.post("/api/v1/jobs:validate", json={**SR, "culture": "C-01"}).json()
    assert "CULTURE_DEGRADED" in r["denied"]
    client.patch(f"/api/v1/cultures/{c.json()['id']}", json={"status": "retired"}, headers=u["ops"])
    assert "CULTURE_UNAVAILABLE" in client.post("/api/v1/jobs:validate", json={**SR, "culture": "C-01"}).json()["denied"]


# ---------------- auth and restart ----------------
def test_token_required_when_configured(tmp_path):
    with TestClient(create_app(settings(tmp_path, api_token="t0ken"))) as c:
        assert c.get("/api/v1/health").status_code == 200
        assert c.get("/api/v1/jobs").status_code == 401
        assert c.get("/api/v1/jobs", headers={"Authorization": "Bearer nope"}).status_code == 401
        assert c.get("/api/v1/jobs", headers={"Authorization": "Bearer t0ken"}).status_code == 200


def test_exposed_host_needs_a_token(tmp_path):
    with pytest.raises(ValidationError):
        Settings(host="0.0.0.0", data_dir=tmp_path)


def test_restart_keeps_jobs_and_marks_interrupted_runs(tmp_path):
    s = settings(tmp_path)
    with TestClient(create_app(s)) as c:
        done = wait(c, submit(c, SR).json()["id"])
    from cellenv_server.db import Database
    db = Database(s.db_path)
    db.update("jobs", "id", done["id"], state="RUNNING")          # as if the process died mid-run
    db.close()
    with TestClient(create_app(s)) as c:
        job = c.get(f"/api/v1/jobs/{done['id']}").json()
        assert job["state"] == "FAILED" and job["code"] == "INTERRUPTED"
        assert c.get("/api/v1/audit/verify").json()["ok"]


def test_a_run_cut_off_by_a_restart_keeps_what_it_had_recorded(tmp_path):
    """The run folder of a dead process becomes the job's result: pulses, charge and an intact chain."""
    s = settings(tmp_path)
    with TestClient(create_app(s)) as c:
        done = wait(c, submit(c, SR).json()["id"])
    out = s.runs_dir / f"stim_response-{done['id']}"
    manifest = json.loads((out / "manifest.json").read_text())
    (out / "run.json").write_text(json.dumps(manifest))            # back to how a run in progress looks
    (out / "manifest.json").unlink()
    (out / "audit.jsonl").write_text("".join((out / "audit.jsonl").read_text().splitlines(True)[:4]))
    from cellenv_server.db import Database
    db = Database(s.db_path)
    db.update("jobs", "id", done["id"], state="RUNNING", manifest=None, output_dir=None, charge_nc=None)
    db.close()
    with TestClient(create_app(s)) as c:
        job = c.get(f"/api/v1/jobs/{done['id']}").json()
        assert job["state"] == "FAILED" and job["code"] == "INTERRUPTED"
        assert job["manifest"]["safety"]["unconfirmed"] == 1        # open, stim, delivered, stim
        chain = c.get(f"/api/v1/audit/jobs/{done['id']}/verify").json()
        assert chain["ok"] and chain["allowed"] == 2


def test_signed_audit(tmp_path):
    with TestClient(create_app(settings(tmp_path, audit_key="k3y"))) as c:
        job = wait(c, submit(c, SR).json()["id"])
        v = c.get("/api/v1/audit/verify").json()
        assert v["ok"] and v["signed"]
        assert c.get(f"/api/v1/audit/jobs/{job['id']}/verify").json()["signed"]
        csv = c.get("/api/v1/audit/export.csv").text
        assert csv.startswith("seq,time,stage") and job["id"] in csv


# ---------------- run provenance and error shape (V&V additions) ----------------
def test_provenance_recorded_on_every_run(client):
    job = wait(client, submit(client, SR).json()["id"])
    prov = client.get(f"/api/v1/jobs/{job['id']}").json()["provenance"]
    assert prov["culture"]["id"] == job["culture_id"]
    assert set(prov["stimulation_before_nc"]) == {"today", "yesterday"}
    assert prov["template"] == {"id": "stim_response", "version": job["template_version"]}
    assert prov["policy_digest"] and prov["server_version"]
    # the next run on the same culture sees this run's charge as prior stimulation
    later = wait(client, submit(client, SR).json()["id"])
    before = client.get(f"/api/v1/jobs/{later['id']}").json()["provenance"]["stimulation_before_nc"]["today"]
    assert before >= job["charge_nc"] > 0


def test_errors_share_one_shape(client):
    r = client.get("/api/v1/jobs/job_nope")
    assert r.status_code == 404 and r.json()["detail"] == {"message": "no such job", "code": "NOT_FOUND"}
    r = client.post("/api/v1/jobs:validate", json={"template": "stim_response"})       # params missing
    assert r.status_code in (200, 422)
    r = client.post("/api/v1/jobs", json={"nonsense": 1}, headers={"Idempotency-Key": "x"})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "SPEC_INVALID" and r.json()["detail"]["message"]


def test_environment_reports_the_gateway_and_its_devices(client):
    """What software is enforcing the limits, asked of the gateway rather than of the machine it runs on."""
    env = client.get("/api/v1/environment").json()
    assert env["spec"] == "cellenv-environment/1"
    assert len(env["digest"]) == 64
    assert env["cellenv"]["cellenv-server"] == env["server_version"]
    assert env["component_count"] == len(env["components"])
    # Every registered device is listed, including one whose agent has never connected: "we do not know
    # what that one is running" is an answer, and leaving the row out would read as "no such device".
    devices = {d["id"]: d for d in env["devices"]}
    assert devices, "a fresh lab registers its simulator"
    assert all("digest" in d for d in devices.values())


def test_result_whose_audit_log_lost_its_end_is_reported(client, tmp_path):
    job = submit(client, SR).json()
    assert wait(client, job["id"])["state"] == "COMPLETED"
    log = next((tmp_path / "data").rglob(f"*{job['id']}/audit.jsonl"))
    log.write_text("".join(log.read_text().splitlines(keepends=True)[:-1]))
    chain = client.get(f"/api/v1/jobs/{job['id']}/results").json()["job_chain"]
    assert not chain["ok"] and chain["broken_at"] == chain["entries"]
