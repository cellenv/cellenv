import json
import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from cellenv.backends.sim import SimDevice
from cellenv_server.core.config import Settings
from cellenv_server.main import create_app
from cellenv_server.services.inventory import activity_drop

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
    assert set(cat) == {"baseline", "stim_response", "reservoir_features", "activity_clamp", "validation"}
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


# ---------------- the order queued runs are taken in ----------------
def _two_cultures(client):
    """Two cultures on the simulator, so the queue has something to choose between."""
    client.post("/api/v1/cultures", json={"label": "C-A", "device": "sim-01"})
    client.post("/api/v1/cultures", json={"label": "C-B", "device": "sim-01"})
    return {c["label"]: c["id"] for c in client.get("/api/v1/cultures").json()}


def test_a_rested_culture_goes_before_one_that_has_been_worked_hard_today(client):
    ids = _two_cultures(client)
    lab = client.app.state.lab
    cap = lab.jobs._day_caps(lab.inventory.culture(ids["C-A"]))[1]
    lab.jobs.store.add(ids["C-A"], time.time(), 0.9 * cap)        # C-A has used most of its day
    scores = lab.jobs.culture_scores()
    assert scores[ids["C-A"]] == pytest.approx(0.1, abs=0.01) and scores[ids["C-B"]] == 1.0

    blocker = submit(client, {"template": "baseline", "params": {"duration_s": 20}, "culture": "SIM-01"}).json()
    wait(client, blocker["id"], states=("RUNNING",))              # the device is busy, so both runs queue
    # submitted first, but on the culture that has had the most today
    first = submit(client, {**SR, "culture": "C-A", "params": {**SR["params"], "trials": 2}}).json()
    second = submit(client, {**SR, "culture": "C-B", "params": {**SR["params"], "trials": 2}}).json()
    client.post(f"/api/v1/jobs/{blocker['id']}:cancel", json={})
    assert wait(client, second["id"])["state"] == "COMPLETED"
    assert wait(client, first["id"])["state"] == "COMPLETED"
    starts = [client.get(f"/api/v1/jobs/{j['id']}").json()["started_at"] for j in (first, second)]
    assert starts[1] < starts[0]                                  # the rested culture ran first
    assert any(e["data"].get("culture_score") == 1.0 for e in client.get("/api/v1/audit").json()["items"]
               if e["stage"] == "assign")


def test_the_same_score_keeps_arrival_order_and_the_queue_says_where_a_run_stands(client):
    ids = _two_cultures(client)
    lab = client.app.state.lab
    long_run = {"template": "baseline", "params": {"duration_s": 20}, "culture": "C-A"}
    running = submit(client, long_run).json()
    wait(client, running["id"], states=("RUNNING",))
    a = submit(client, {**SR, "culture": "C-A"}).json()
    b = submit(client, {**SR, "culture": "C-B"}).json()
    assert [client.get(f"/api/v1/jobs/{j['id']}").json()["queue"]["position"] for j in (a, b)] == [1, 2]

    lab.jobs.store.add(ids["C-A"], time.time(), 0.5 * lab.jobs._day_caps(lab.inventory.culture(ids["C-A"]))[1])
    swapped = [client.get(f"/api/v1/jobs/{j['id']}").json()["queue"] for j in (a, b)]
    assert [q["position"] for q in swapped] == [2, 1]            # C-B now has the better claim
    assert swapped[0]["score"] == pytest.approx(0.5, abs=0.01) and swapped[1]["score"] == 1.0
    # and what the workbench offers a new run matches
    v = client.post("/api/v1/jobs:validate", json={**SR, "culture": "C-A"}).json()
    assert v["queue"]["position"] == 3 and v["queue"]["score"] == pytest.approx(0.5, abs=0.01)
    assert client.post("/api/v1/jobs:validate", json={**SR, "culture": "C-B"}).json()["queue"]["score"] == 1.0
    client.post(f"/api/v1/jobs/{running['id']}:cancel", json={})
    for j in (a, b):
        client.post(f"/api/v1/jobs/{j['id']}:cancel", json={})


def test_the_score_is_answered_for_a_culture_even_with_nothing_waiting(client):
    """A caller that asks about a culture gets its score, not null because the queue happens to be empty."""
    q = client.post("/api/v1/jobs:validate", json=SR).json()["queue"]
    assert q["ahead"] == 0 and q["score"] == 1.0
    assert client.get("/api/v1/devices").json()[0]["queue"]["score"] is None      # no culture named


def test_a_culture_without_a_health_score_or_a_cap_is_not_put_last(client, tmp_path):
    """What is not known is not held against a culture: a fresh one competes with a healthy one."""
    ids = _two_cultures(client)
    lab = client.app.state.lab
    lab.db.update("cultures", "id", ids["C-A"], health=1.0)
    assert lab.jobs.culture_scores() == {i: 1.0 for i in ids.values()}


# ---------------- a template that leaves a culture less active ----------------
@pytest.fixture
def fading(monkeypatch):
    """Every pulse takes away a fifth of the simulated culture's activity: four pulses leave 41% of it."""
    stim = SimDevice.stim

    def weaken(self, channels, pulse):
        self.base = self.base * 0.8
        return stim(self, channels, pulse)
    monkeypatch.setattr(SimDevice, "stim", weaken)
    return monkeypatch


FADE = {"template": "stim_response", "params": {"channels": [27], "trials": 4, "baseline_s": 5}}


def test_a_template_that_leaves_a_culture_less_active_is_held_until_an_operator_releases_it(client, fading):
    job = wait(client, submit(client, FADE).json()["id"])
    assert job["state"] == "COMPLETED"                              # the run itself went as planned
    assert next(e for e in job["events"] if e["kind"] == "hold")["data"]["drop"] == pytest.approx(0.59, abs=0.05)
    culture = client.get("/api/v1/cultures").json()[0]
    held = culture["holds"][0]
    assert (held["template"], held["job_id"], len(culture["holds"])) == ("stim_response", job["id"], 1)

    r = client.post("/api/v1/jobs:validate", json=FADE).json()
    assert not r["allowed"] and r["denied"] == ["TEMPLATE_HELD"]
    assert submit(client, FADE).json()["state"] == "REJECTED"
    # another template still runs, and so does looking at the culture without stimulating it
    quiet = {"template": "baseline", "params": {"duration_s": 2}}
    assert wait(client, submit(client, quiet).json()["id"])["state"] == "COMPLETED"
    # and another culture is not affected
    client.post("/api/v1/cultures", json={"label": "C-02", "device": "sim-01"})
    assert client.post("/api/v1/jobs:validate", json={**FADE, "culture": "C-02"}).json()["allowed"]

    u, url = _users(client), f"/api/v1/cultures/{culture['id']}/holds/stim_response:release"
    assert client.post(url, json={"note": "ok"}, headers=u["res"]).status_code == 403
    assert client.post(url, json={"note": "  "}, headers=u["ops"]).status_code == 422                # say what was checked
    assert client.post(url, json={"note": "activity is back"}, headers=u["ops"]).json()["holds"] == []
    assert client.post(url, json={"note": "again"}, headers=u["ops"]).status_code == 409
    assert client.post("/api/v1/jobs:validate", json=FADE).json()["allowed"]
    entries = [e for e in client.get("/api/v1/audit").json()["items"] if e["stage"] == "health" and "template" in e["message"]]
    assert {(e["decision"], e["code"]) for e in entries} == {("deny", "TEMPLATE_HELD"), ("record", None)}
    assert any("by ops: activity is back" in e["message"] for e in entries)
    assert client.get("/api/v1/audit/verify").json()["ok"]
    # it is judged again each time it runs
    wait(client, submit(client, FADE).json()["id"])
    assert len(client.get("/api/v1/cultures").json()[0]["holds"]) == 1


def test_a_run_already_queued_waits_for_the_release(client, fading):
    jobs = [submit(client, FADE).json()["id"] for _ in range(2)]
    wait(client, jobs[0])
    time.sleep(1.5)                                                 # longer than one scheduler pass
    waiting = client.get(f"/api/v1/jobs/{jobs[1]}").json()
    assert waiting["state"] == "QUEUED" and waiting["queue"]["held"]
    client.post("/api/v1/cultures/cul_sim01/holds/stim_response:release", json={"note": "checked"})
    assert wait(client, jobs[1])["state"] == "COMPLETED"


def test_a_hold_survives_a_restart(tmp_path, fading):
    with TestClient(create_app(settings(tmp_path))) as c:
        wait(c, submit(c, FADE).json()["id"])
    with TestClient(create_app(settings(tmp_path))) as c:
        assert c.post("/api/v1/jobs:validate", json=FADE).json()["denied"] == ["TEMPLATE_HELD"]


def test_the_drop_that_holds_is_a_setting_and_1_never_holds(tmp_path, fading):
    with TestClient(create_app(settings(tmp_path, activity_drop_hold=1))) as c:
        wait(c, submit(c, FADE).json()["id"])
        assert c.get("/api/v1/cultures").json()[0]["holds"] == []
    with pytest.raises(ValidationError):
        settings(tmp_path, activity_drop_hold=0)


def test_a_drop_is_told_from_counting_noise():
    def stats(hz, seconds=10.0, channels=64):
        return {"mean_rate_hz": hz, "duration_s": seconds, "per_channel_hz": [hz] * channels}
    assert activity_drop(stats(2.0), stats(1.0)) == pytest.approx(0.5)
    assert activity_drop(stats(2.0), stats(0.0)) == 1.0
    assert activity_drop(stats(2.0), stats(3.0)) is None
    assert activity_drop(stats(0.0), stats(0.0)) is None
    assert activity_drop(None, stats(1.0)) is None and activity_drop(stats(1.0), None) is None
    assert activity_drop(stats(0.02, 5), stats(0.01, 5)) is None    # 6 spikes, then 3
    with pytest.raises(ValueError):
        activity_drop(stats(float("nan")), stats(1.0))


def test_a_run_whose_activity_record_cannot_be_read_is_not_completed(client, monkeypatch):
    monkeypatch.setattr("cellenv.runner.firing_stats", lambda w: {"mean_rate_hz": 1.0})
    job = wait(client, submit(client, FADE).json()["id"])
    assert (job["state"], job["code"]) == ("FAILED", "RESULT_CORRUPT")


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


# ---------------- what a culture is ----------------
HUMAN = {"name": "Homo sapiens", "id": "NCBITaxon:9606"}


def test_a_culture_description_reaches_the_result_and_each_run_keeps_its_own(client):
    r = client.put("/api/v1/cultures/SIM-01/description", json={"species": "human", "cell_line": "KOLF2.1J (CVCL_B5P3)"})
    want = {"species": HUMAN, "cell_line": {"name": "KOLF2.1J", "id": "RRID:CVCL_B5P3"}}
    assert r.status_code == 200 and r.json()["description"] == want
    first = wait(client, submit(client, SR).json()["id"])
    assert first["manifest"]["culture"] == {"id": first["culture_id"], **want}
    assert first["provenance"]["culture"]["description"] == want

    assert client.put("/api/v1/cultures/SIM-01/description", json={"species": "mouse"}).json()["description"]["species"]["id"] == "NCBITaxon:10090"
    assert client.get(f"/api/v1/jobs/{first['id']}").json()["manifest"]["culture"]["species"] == HUMAN
    assert client.put("/api/v1/cultures/SIM-01/description", json={}).json()["description"] is None
    log = [e for e in client.get("/api/v1/audit").json()["items"] if "described by" in e["message"]]
    assert len(log) == 3


def test_a_line_with_the_wrong_species_is_refused_and_one_already_on_record_still_runs(client):
    r = client.put("/api/v1/cultures/SIM-01/description", json={"species": "human", "cell_line": "Neuro-2a (CVCL_0470)"})
    assert r.status_code == 422 and "Mus musculus" in r.json()["detail"]["message"]
    old = {"species": HUMAN, "cell_line": {"name": "Neuro-2a", "id": "RRID:CVCL_0470"}}     # saved before the check existed
    client.app.state.lab.db.update("cultures", "id", "cul_sim01", description=old)
    job = wait(client, submit(client, SR).json()["id"])
    assert job["state"] == "COMPLETED" and job["manifest"]["culture"]["cell_line"] == old["cell_line"]


def test_the_vocabulary_is_served_with_its_definitions(client):
    from cellenv.terms import terms
    r = client.get("/api/v1/terms").json()
    assert set(r["concepts"]) == set(terms()["concepts"]) and all(c["definition"] for c in r["concepts"].values())
    assert "definition" not in terms()["concepts"]["policy"]                   # the shared copy is not changed


def test_a_culture_can_be_described_when_it_is_added(client):
    r = client.post("/api/v1/cultures", json={"label": "C-9", "device": "sim-01", "cell_type": "neuron"})
    assert r.status_code == 201 and r.json()["description"] == {"cell_type": {"name": "neuron", "id": "CL:0000540"}}
    r = client.post("/api/v1/cultures", json={"label": "C-10", "device": "sim-01", "species": "CL:0000540"})
    assert r.status_code == 422 and "species" in r.json()["detail"]["message"]
    assert "C-10" not in {c["label"] for c in client.get("/api/v1/cultures").json()}
    assert client.put("/api/v1/cultures/nope/description", json={}).status_code == 404


def test_only_who_manages_cultures_may_describe_one(client):
    token = client.post("/api/v1/users", json={"name": "r", "role": "researcher"}).json()["token"]
    r = client.put("/api/v1/cultures/SIM-01/description", json={"species": "human"}, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 403


def test_a_database_from_before_descriptions_keeps_its_cultures(tmp_path):
    import sqlite3

    from cellenv_server.db import MIGRATIONS, Database
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as db:
        db.executescript(";".join(MIGRATIONS[:2]) + "; PRAGMA user_version=2;")
        db.execute("INSERT INTO devices (id,name,kind,driver,created_at) VALUES ('d','d','sim','inproc',0)")
        db.execute("INSERT INTO cultures (id,label,device_id,status,created_at) VALUES ('c','C-1','d','active',0)")
    db.close()
    new = Database(path)
    row = new.one("SELECT * FROM cultures")
    assert (row["label"], row["description"], new.schema_version) == ("C-1", None, len(MIGRATIONS))
    new.close()


def test_server_cli_describes_a_culture(tmp_path, monkeypatch, capsys):
    from cellenv_server import cli
    monkeypatch.setattr(cli, "get_settings", lambda: settings(tmp_path))
    cli.main(["culture", "add", "C-1", "--device", "sim-01", "--species", "human"])
    cli.main(["culture", "describe", "C-1", "--cell-line", "KOLF2.1J (CVCL_B5P3)"])
    assert "KOLF2.1J (RRID:CVCL_B5P3)" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="species"):
        cli.main(["culture", "describe", "C-1", "--species", "CL:0000540"])


# ---------------- culture timeline ----------------
def test_timeline_puts_a_run_on_its_day_with_the_cap_it_ran_under(tmp_path):
    from cellenv_envelope import CultureStore
    from cellenv_server.db import Database
    s = settings(tmp_path)
    day = 86400
    with TestClient(create_app(s)) as c:
        old = wait(c, submit(c, SR).json()["id"])
        new = wait(c, submit(c, SR).json()["id"])
    # two days ago, at a health that halves the budget; the day in between has nothing
    db = Database(s.db_path)
    prov = json.loads(json.dumps(old["provenance"]))
    prov["culture"]["health"] = 0.6
    db.update("jobs", "id", old["id"], started_at=old["started_at"] - 2 * day, provenance=prov)
    db.update("cultures", "id", "cul_sim01", created_at=time.time() - 2 * day)
    db.close()
    CultureStore(str(s.culture_ledger)).add("cul_sim01", time.time() - 2 * day, 7.0)
    with TestClient(create_app(s)) as c:
        r = c.get("/api/v1/cultures/SIM-01/timeline").json()
        assert c.get("/api/v1/cultures/nope/timeline").status_code == 404
        budget = next(x for x in c.get("/api/v1/cultures").json() if x["label"] == "SIM-01")["budget"]
    past, between, today = r["days"]                                      # nothing before the culture was added
    assert [x["id"] for x in past["runs"]] == [old["id"]] and [x["id"] for x in today["runs"]] == [new["id"]]
    assert (past["cap_nc"], past["full_cap_nc"], past["charge_nc"]) == (10_000, 20_000, 7.0)
    assert between["runs"] == [] and between["cap_nc"] is None and between["health"] is None
    assert today["cap_nc"] == budget["cap_nc"] and round(today["charge_nc"], 1) == budget["used_nc"]
    run = today["runs"][0]
    assert run["charge_nc"] == run["delivered_nc"] == new["manifest"]["total_charge_nc"]
    assert run["planned_nc"] is None and run["amplitude_ua"] is None      # left at the template's default


def test_timeline_does_not_report_a_plan_as_charge(tmp_path):
    """A run with no result has only the charge that was planned, and says so."""
    s = settings(tmp_path)
    with TestClient(create_app(s)) as c:
        done = wait(c, submit(c, SR).json()["id"])
    from cellenv_server.db import Database
    db = Database(s.db_path)
    db.update("jobs", "id", done["id"], manifest=None, state="FAILED", code="INTERRUPTED")
    db.close()
    with TestClient(create_app(s)) as c:
        run = c.get("/api/v1/cultures/SIM-01/timeline").json()["days"][-1]["runs"][0]
    assert run["charge_nc"] is None and run["planned_nc"] > 0 and run["code"] == "INTERRUPTED"


# ---------------- pulses of a run ----------------
def test_the_pulses_of_a_run_come_with_the_limits_they_were_held_to(client):
    first = wait(client, submit(client, SR).json()["id"])
    job = wait(client, submit(client, SR).json()["id"])
    r = client.get(f"/api/v1/jobs/{job['id']}/pulses").json()
    assert r["total"] == len(r["pulses"]) == 5 and {p["outcome"] for p in r["pulses"]} == {"delivered"}
    assert [p["t_s"] for p in r["pulses"]] == sorted(p["t_s"] for p in r["pulses"])
    assert round(sum(p["charge_nc"] for p in r["pulses"]), 4) == job["manifest"]["total_charge_nc"]
    policy = json.loads((Path(job["output_dir"]) / "policy.json").read_text())
    assert r["limits"]["max_amplitude_ua"] == policy["max_amplitude_ua"]          # health is high: nothing is narrowed
    assert r["day_before_nc"] in (first["manifest"]["total_charge_nc"], 0, None)  # 0 or null only across midnight
    assert client.get("/api/v1/jobs/nope/pulses").status_code == 404


def test_a_denied_pulse_says_which_limit_and_a_wrong_policy_gives_no_limits(tmp_path):
    from cellenv_envelope import AuditLog, EnvelopeViolation, Guard, Policy, Pulse
    from cellenv_server.services.share import pulse_log
    policy = Policy(max_amplitude_ua=2.0, health_tiers=((0.0, 0.5), (0.8, 1.0)))
    g = Guard(policy, "c", 0.6, audit=AuditLog(path=tmp_path / "audit.jsonl"))
    g.admit(1.0, [1], Pulse(amplitude_ua=1.0, width_us=200))
    for t, ua in ((1.01, 1.0), (2.0, 1.5)):
        with pytest.raises(EnvelopeViolation):
            g.admit(t, [1], Pulse(amplitude_ua=ua, width_us=200))
    (tmp_path / "policy.json").write_text(json.dumps(policy.to_dict()))
    r = pulse_log(tmp_path)
    assert [(p["outcome"], p["code"]) for p in r["pulses"]] == [("unconfirmed", None), ("denied", "RATE"), ("denied", "AMPLITUDE")]
    assert r["limits"]["max_amplitude_ua"] == 1.0                                 # halved at this health
    (tmp_path / "policy.json").write_text(json.dumps(Policy(max_amplitude_ua=3.0).to_dict()))
    assert pulse_log(tmp_path)["limits"] is None


# ---------------- sharing ----------------
def test_every_shared_number_is_counted_again_from_the_records(client):
    job = wait(client, submit(client, SR).json()["id"])
    r = client.get(f"/api/v1/jobs/{job['id']}/share").json()
    assert r["problems"] == [] and r["simulated"] and r["pulses"] == 5 and all(f["ok"] for f in r["files"])
    assert set(r["missing"]) == {"species", "cell_line", "cell_type"}
    n = {f["key"]: f for f in r["figures"]}
    assert set(n) == {"total_charge_nc", "delivered_charge_nc", "unconfirmed", "failed", "denied", "health", "policy_digest",
                      "mean_evoked_spikes_per_trial", "response_probability"}
    assert n["total_charge_nc"]["counted"] == job["manifest"]["total_charge_nc"] and n["total_charge_nc"]["entries"] == 5
    assert [e["kind"] for e in n["total_charge_nc"]["sample"]] == ["stim"] * 4 and n["total_charge_nc"]["sample"][-1]["seq"] == 9
    assert client.get("/api/v1/jobs/nope/share").status_code == 404


@pytest.mark.parametrize("change", ["file", "chain", "number", "manifest"])
def test_a_result_that_does_not_match_its_records_is_not_exported(client, tmp_path, change):
    """`number` is the one checksums cannot see: the manifest itself says something its log does not."""
    from cellenv_server.db import Database
    job = wait(client, submit(client, SR).json()["id"])
    out = Path(job["output_dir"])
    m = job["manifest"]
    if change == "file":
        (out / "events.jsonl").write_text("{}\n")
    elif change == "chain":
        log = (out / "audit.jsonl").read_text().splitlines(True)[:-1]
        (out / "audit.jsonl").write_text("".join(log))
        import hashlib
        next(f for f in m["files"] if f["name"] == "audit.jsonl")["sha256"] = hashlib.sha256("".join(log).encode()).hexdigest()
    elif change == "number":
        m["total_charge_nc"] = 1.0
    (out / "manifest.json").write_text(json.dumps({**m, "state": "FAILED"} if change == "manifest" else m))
    db = Database(tmp_path / "data" / "cellenv.db")
    db.update("jobs", "id", job["id"], manifest=m)
    db.close()
    want = {"file": "FILE_CHANGED: events.jsonl", "chain": "AUDIT_BROKEN", "number": "NUMBER_DIFFERS: total_charge_nc",
            "manifest": "FILE_CHANGED: manifest.json"}[change]
    assert any(p.startswith(want) for p in client.get(f"/api/v1/jobs/{job['id']}/share").json()["problems"])
    r = client.get(f"/api/v1/jobs/{job['id']}/crate")
    assert r.status_code == 409 and want in r.json()["detail"]["message"]


def test_crate_download_says_who_and_under_what_licence(client):
    import io
    import zipfile
    job = wait(client, submit(client, SR).json()["id"])
    url = f"/api/v1/jobs/{job['id']}/crate"
    r = client.get(url, params={"license": "https://spdx.org/licenses/CC-BY-4.0", "author": ["Ada Lovelace (0000-0002-1825-0097)", "B. Lee"]})
    assert r.status_code == 200 and f"{job['id']}-SIMULATED.crate.zip" in r.headers["content-disposition"]
    z = zipfile.ZipFile(io.BytesIO(r.content))
    text = z.read("ro-crate-metadata.json").decode()
    assert "CC-BY-4.0" in text and "0000-0002-1825-0097" in text and "B. Lee" in text
    assert {f["name"] for f in job["manifest"]["files"]} < set(z.namelist())
    assert "No licence stated" in zipfile.ZipFile(io.BytesIO(client.get(url).content)).read("ro-crate-metadata.json").decode()
    assert client.get(url, params={"license": "CC-BY"}).status_code == 422


def test_a_rejected_job_has_nothing_to_share(client):
    job = submit(client, {"template": "stim_response", "params": {"channels": [0]}}).json()
    assert job["state"] == "REJECTED"
    assert client.get(f"/api/v1/jobs/{job['id']}/share").status_code == 409
    assert client.get(f"/api/v1/jobs/{job['id']}/crate").status_code == 409


# ---------------- the array a run was on, not the policy's ceiling ----------------

def _finished_run(tmp_path, *, channel_count: int, active_channels: int) -> Path:
    """A result package as a run leaves one, for the part of health that asks how much is alive."""
    out = tmp_path / f"run-{channel_count}"
    out.mkdir()
    (out / "manifest.json").write_text(json.dumps(
        {"device": {"backend": "sim", "channel_count": channel_count, "simulated": True}}))
    (out / "baseline_post.json").write_text(json.dumps(
        {"active_channels": active_channels, "mean_rate_hz": 2.5}))
    return out


@pytest.mark.parametrize("device", ["rig-7", None, 7, ["sim"]])
def test_a_manifest_whose_device_is_not_an_object_does_not_stop_the_queue(client, tmp_path, device):
    """One odd manifest used to leave the job RUNNING, the device unreachable and the next job queued."""
    ids = _two_cultures(client)
    lab = client.app.state.lab
    dev = lab.inventory.devices()[0]
    out = _finished_run(tmp_path, channel_count=64, active_channels=64)
    (out / "manifest.json").write_text(json.dumps({"device": device}))
    job = {"id": "job_odd", "culture_id": ids["C-A"], "device_id": dev["id"], "template": "baseline"}

    lab.jobs._after_run(job, "COMPLETED", {"active_channels": 64, "mean_rate_hz": 2.5}, out)

    # the run is scored against the channel count the handshake gave, and nothing raised on the way
    assert lab.inventory.health_history(ids["C-A"])[-1]["active_ratio"] == pytest.approx(1.0, abs=0.001)


@pytest.mark.parametrize(("channel_count", "active", "ratio"), [
    (32, 32, 1.0),      # a shank with every site alive is a whole culture, not 32/64 of one
    (256, 256, 1.0),
    (256, 64, 0.25),    # and a dense array with three quarters silent says so
    (64, 32, 0.5),
])
def test_health_counts_the_array_the_run_was_on(client, tmp_path, channel_count, active, ratio):
    ids = _two_cultures(client)
    lab = client.app.state.lab
    device = lab.inventory.devices()[0]
    job = {"id": "job_test", "culture_id": ids["C-A"], "device_id": device["id"], "template": "baseline"}
    out = _finished_run(tmp_path, channel_count=channel_count, active_channels=active)

    lab.jobs._after_run(job, "COMPLETED", {"active_channels": active, "mean_rate_hz": 2.5}, out)

    sample = lab.inventory.health_history(ids["C-A"])[-1]
    assert sample["active_ratio"] == pytest.approx(ratio, abs=0.001)
    # and the device now says what its array held, which its handshake could not
    assert lab.inventory.device(device["id"])["info"]["device_channel_count"] == channel_count


def test_a_replay_run_does_not_touch_the_culture_s_record(client, tmp_path):
    """A recording played back is the recorded device's past, not a look at this culture now."""
    ids = _two_cultures(client)
    lab = client.app.state.lab
    device = lab.inventory.devices()[0]
    lab.db.update("cultures", "id", ids["C-A"], health=0.9, rest_until=0)
    out = _finished_run(tmp_path, channel_count=32, active_channels=4)
    manifest = json.loads((out / "manifest.json").read_text())
    manifest["device"]["backend"] = "replay"
    (out / "manifest.json").write_text(json.dumps(manifest))
    job = {"id": "job_replay", "culture_id": ids["C-A"], "device_id": device["id"], "template": "baseline"}

    lab.jobs._after_run(job, "COMPLETED", {"active_channels": 4, "mean_rate_hz": 0.2}, out, replayed=True)

    culture = lab.inventory.culture(ids["C-A"])
    assert culture["health"] == 0.9                       # a quiet recording is not a culture going quiet
    assert culture["rest_until"] == 0
    assert lab.inventory.health_history(ids["C-A"]) == []
    assert "device_channel_count" not in (lab.inventory.device(device["id"])["info"] or {})


def _hardware(client, name="rig-1"):
    """A registered hardware device with a culture on it, as a lab would have before its first run."""
    r = client.post("/api/v1/devices", json={"name": name, "kind": "mea"})
    assert r.status_code == 201, r.text
    body = r.json()
    dev = body.get("device", body)
    lab = client.app.state.lab
    lab.inventory.add_culture(f"{name}-A", dev["id"], None, None, None)
    lab.db.update("devices", "id", dev["id"], agent_version="1.0.0",
                  info={"backend": "rig", "device_kind": "mea", "channel_count": 64, "layout": "mea-60"})
    return lab.inventory.device(dev["id"])


def _passing_validation(client, device_id: str, round_trip_p99: float | None = None, tag: str = "",
                        **over) -> str:
    """A finished validation run on that device, as the template leaves one."""
    lab = client.app.state.lab
    jid = f"job_val_{device_id[-6:]}{tag}"
    record = {"spec": "cellenv-validation/1", "verdict": "pass",
              "device": {"backend": "rig", "layout": "mea-60", "adapter_version": "1.0.0", "firmware": None,
                         **over},
              "items": [{"id": i, "gate": True, "verdict": "pass"} for i in ("device_spec", "limits")]
                       + [{"id": "round_trip", "gate": round_trip_p99 is not None,
                           "verdict": "pass" if round_trip_p99 is not None else "not_run",
                           "p99": round_trip_p99}]}
    cul = lab.inventory.cultures(device_id)[0]
    # The limits in force when it ran, as `submit` records them: a later run compares them with its own.
    layers = lab.policies.layers(lab.inventory.device(device_id), None, None)
    site = layers[0].policy
    for layer in layers[1:]:
        site = site.intersect(layer.policy)
    lab.db.insert("jobs", {"id": jid, "template": "validation", "template_version": "1.0.0", "params": {},
                           "device_id": device_id, "culture_id": cul["id"], "project": None,
                           "state": "COMPLETED", "code": None, "error": None,
                           "policy": {"site": site.to_dict()},
                           "created_by": "usr_test", "idempotency_key": jid, "simulated": 0,
                           "estimate_s": None, "charge_nc": 0, "progress": None, "cancel_requested": 0,
                           "lease_until": None, "output_dir": None, "summary": record, "manifest": None,
                           "created_at": time.time(), "assigned_at": None, "acked_at": None,
                           "started_at": None, "ended_at": time.time(), "updated_at": time.time()})
    return jid


def test_a_validation_that_failed_is_not_read_past_to_an_older_pass(client):
    """A check that failed is the newest thing anybody measured on the device. Reading past it to an older
    pass is how a device that has just failed its limits keeps running."""
    dev = _hardware(client, "rig-fail")
    lab = client.app.state.lab
    passed = _passing_validation(client, dev["id"])
    lab.db.update("jobs", "id", passed, ended_at=time.time() - 600)
    assert lab.jobs.validation_for(lab.inventory.device(dev["id"]))["job_id"] == passed

    newer = _passing_validation(client, dev["id"], tag="_b")
    record = lab.db.one("SELECT summary FROM jobs WHERE id=?", (newer,))["summary"]
    record["verdict"] = "fail"
    for i in record["items"]:
        if i["id"] == "limits":
            i["verdict"] = "fail"
    lab.db.update("jobs", "id", newer, summary=record, ended_at=time.time())

    assert lab.jobs.validation_for(lab.inventory.device(dev["id"])) is None
    r = submit(client, {"template": "baseline", "params": {"duration_s": 1}, "device": dev["id"]})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "VALIDATION_REQUIRED"


def test_a_record_that_measured_nothing_does_not_hide_an_older_pass(client):
    """`incomplete` is a check that concluded nothing -- a lab that declared no spec, say -- and a run must
    not be refused over one when a pass taken on the same device still stands."""
    dev = _hardware(client, "rig-thin")
    lab = client.app.state.lab
    passed = _passing_validation(client, dev["id"])
    lab.db.update("jobs", "id", passed, ended_at=time.time() - 600)
    nothing = _passing_validation(client, dev["id"], tag="_b")
    record = lab.db.one("SELECT summary FROM jobs WHERE id=?", (nothing,))["summary"]
    record["verdict"] = "incomplete"
    for i in record["items"]:
        if i["id"] == "device_spec":
            i["verdict"] = "not_run"          # the lab had declared nothing, so nothing was compared
    lab.db.update("jobs", "id", nothing, summary=record, ended_at=time.time())

    assert lab.jobs.validation_for(lab.inventory.device(dev["id"]))["job_id"] == passed


def test_a_validation_is_measured_against_the_spec_the_lab_declared(client):
    """A researcher who writes the spec their own check is graded on has checked nothing."""
    dev = _hardware(client, "rig-declared")
    r = submit(client, {"template": "validation", "device": dev["id"],
                        "params": {"declared": {"channel_count": 1, "layout": "mea-60", "calls": []}}})
    assert r.status_code == 400 and "the spec the lab declared" in r.json()["detail"]["message"]

    url = f"/api/v1/devices/{dev['id']}/declaration"
    bad = client.put(url, json={"declared": {"note": "x"}})
    assert bad.status_code == 400 and "not part of a device spec" in bad.json()["detail"]["message"]
    thin = client.put(url, json={"declared": {"channel_count": 60}})
    assert thin.status_code == 400 and "has to name" in thin.json()["detail"]["message"]

    declared = {"layout": "mea-60", "channel_count": 60, "calls": ["stim", "observe"]}
    ok = client.put(url, json={"declared": declared})
    assert ok.status_code == 200 and ok.json()["declared"] == declared

    queued = submit(client, {"template": "validation", "device": dev["id"]})
    assert queued.status_code == 202, queued.text
    assert client.app.state.lab.jobs.get(queued.json()["id"])["params"]["declared"] == declared


def test_a_validation_may_be_run_again_from_the_parameters_of_the_last_one(client):
    """The console fills a new submission from an earlier run's parameters, so a validation run again
    carries the declaration the server itself put in. Refusing that is refusing the lab's own words."""
    dev = _hardware(client, "rig-again")
    declared = {"layout": "mea-60", "channel_count": 60, "calls": ["stim", "observe"]}
    assert client.put(f"/api/v1/devices/{dev['id']}/declaration",
                      json={"declared": declared}).status_code == 200

    again = submit(client, {"template": "validation", "device": dev["id"],
                            "params": {"declared": dict(reversed(list(declared.items())))}})
    assert again.status_code == 202, again.text
    # and a preflight answers what the submission would, rather than accepting what it then refuses
    check = client.post("/api/v1/jobs:validate", json={"template": "validation", "device": dev["id"],
                                                      "params": {"declared": {"layout": "hex-61",
                                                                              "channel_count": 61,
                                                                              "calls": ["stim"]}}})
    assert check.status_code == 400 and "the spec the lab declared" in check.json()["detail"]["message"]


def test_a_slow_round_trip_refuses_the_loops_it_is_too_slow_for_and_not_the_device(client):
    """One researcher validating with `decide_every_ms=1` must not take a whole rig out of service. The
    round trip is a time, measured against whatever interval that person asked for; a run that closes no
    loop does not care, and a loop that would run late is already answered with LOOP_TOO_SLOW."""
    dev = _hardware(client, "rig-slow")
    lab = client.app.state.lab
    jid = _passing_validation(client, dev["id"], round_trip_p99=80.0)
    record = lab.db.one("SELECT summary FROM jobs WHERE id=?", (jid,))["summary"]
    record["verdict"] = "fail"
    for i in record["items"]:
        if i["id"] == "round_trip":
            i["verdict"] = "fail"             # it was asked for a 1 ms loop and measured 80
    lab.db.update("jobs", "id", jid, summary=record)

    stands = lab.jobs.validation_for(lab.inventory.device(dev["id"]))
    assert stands and stands["job_id"] == jid and stands["round_trip_p99_ms"] == 80.0
    assert submit(client, {"template": "baseline", "params": {"duration_s": 1},
                           "device": dev["id"]}).status_code == 202
    loop = submit(client, {"template": "activity_clamp",
                           "params": {"channels": [27], "sense_channels": [28], "duration_s": 2,
                                      "window_ms": 50},
                           "device": dev["id"]})
    assert loop.status_code == 409 and loop.json()["detail"]["code"] == "LOOP_TOO_SLOW"


def test_a_declaration_the_lab_changes_does_not_leave_an_old_pass_standing(client):
    """A record agreed with the array the lab declared then. Declaring another one is a thing nobody has
    checked this device against."""
    dev = _hardware(client, "rig-redeclared")
    lab = client.app.state.lab
    url = f"/api/v1/devices/{dev['id']}/declaration"
    first = {"layout": "mea-60", "channel_count": 60, "calls": ["stim"]}
    assert client.put(url, json={"declared": first}).status_code == 200
    jid = _passing_validation(client, dev["id"])
    record = lab.db.one("SELECT summary FROM jobs WHERE id=?", (jid,))["summary"]
    record["declared"] = first
    lab.db.update("jobs", "id", jid, summary=record)
    assert lab.jobs.validation_for(lab.inventory.device(dev["id"]))["job_id"] == jid

    assert client.put(url, json={"declared": {**first, "channel_count": 61}}).status_code == 200

    assert lab.jobs.validation_for(lab.inventory.device(dev["id"])) is None


def test_a_limit_the_device_did_not_refuse_is_not_buried_by_redeclaring(client):
    """Items 1 and 2 are measured against the lab's sentence, so another sentence retires them. Item 3 is
    measured on the device: a pulse past the ceiling that it delivered is a fault of the wiring, and
    writing an old declaration back must not bring a pass from before it back with it."""
    dev = _hardware(client, "rig-rewritten")
    lab = client.app.state.lab
    url = f"/api/v1/devices/{dev['id']}/declaration"
    first = {"layout": "mea-60", "channel_count": 60, "calls": ["stim"]}
    assert client.put(url, json={"declared": first}).status_code == 200
    passed = _passing_validation(client, dev["id"])
    record = lab.db.one("SELECT summary FROM jobs WHERE id=?", (passed,))["summary"]
    record["declared"] = first
    lab.db.update("jobs", "id", passed, summary=record, ended_at=time.time() - 600)

    # Under another declaration the device delivered a pulse it should have refused.
    other = {**first, "channel_count": 61}
    assert client.put(url, json={"declared": other}).status_code == 200
    failed = _passing_validation(client, dev["id"], tag="_b")
    record = lab.db.one("SELECT summary FROM jobs WHERE id=?", (failed,))["summary"]
    record["declared"], record["verdict"] = other, "fail"
    for i in record["items"]:
        if i["id"] == "limits":
            i["verdict"] = "fail"
    lab.db.update("jobs", "id", failed, summary=record, ended_at=time.time())
    assert lab.jobs.validation_for(lab.inventory.device(dev["id"])) is None

    # The first declaration back again: the older pass must not stand over that failure.
    assert client.put(url, json={"declared": first}).status_code == 200
    assert lab.jobs.validation_for(lab.inventory.device(dev["id"])) is None
    r = submit(client, {"template": "baseline", "params": {"duration_s": 1}, "device": dev["id"]})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "VALIDATION_REQUIRED"


def test_a_limit_the_device_did_not_refuse_is_not_buried_by_a_policy_that_changed_back(client):
    """Item 3 is measured against the ceilings in force then, so another policy retires what it proves
    about a device that passed. A device that delivered a pulse it was asked to refuse is wired wrong
    under any ceiling, and lowering a limit and raising it back must not bring an older pass with it."""
    dev = _hardware(client, "rig-repolicied")
    lab = client.app.state.lab
    passed = _passing_validation(client, dev["id"])
    lab.db.update("jobs", "id", passed, ended_at=time.time() - 600)
    assert lab.jobs.validation_for(lab.inventory.device(dev["id"]))["job_id"] == passed

    # The same device, failing its limits under a policy that is not the one in force now.
    failed = _passing_validation(client, dev["id"], tag="_b")
    row = lab.db.one("SELECT summary, policy FROM jobs WHERE id=?", (failed,))
    record, policy = row["summary"], row["policy"]
    record["verdict"] = "fail"
    for i in record["items"]:
        if i["id"] == "limits":
            i["verdict"] = "fail"
    policy["site"]["max_amplitude_ua"] = policy["site"]["max_amplitude_ua"] / 2
    lab.db.update("jobs", "id", failed, summary=record, policy=policy, ended_at=time.time())

    assert lab.jobs.validation_for(lab.inventory.device(dev["id"])) is None
    r = submit(client, {"template": "baseline", "params": {"duration_s": 1}, "device": dev["id"]})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "VALIDATION_REQUIRED"


def test_a_limit_the_device_did_not_refuse_is_not_buried_by_a_field_that_went_stale(client):
    """An array rewired, or a firmware stepped up, on a rig whose handshake has not been read yet leaves
    the old answer on the server. A record taken on the other answer is not the device the server
    describes, but the limit it failed to refuse is still a fault of that rig."""
    dev = _hardware(client, "rig-stale")
    lab = client.app.state.lab
    passed = _passing_validation(client, dev["id"])
    lab.db.update("jobs", "id", passed, ended_at=time.time() - 600)
    assert lab.jobs.validation_for(lab.inventory.device(dev["id"]))["job_id"] == passed

    failed = _passing_validation(client, dev["id"], tag="_b", layout="hd-16x16")   # the device says mea-60
    record = lab.db.one("SELECT summary FROM jobs WHERE id=?", (failed,))["summary"]
    record["verdict"] = "fail"
    for i in record["items"]:
        if i["id"] == "limits":
            i["verdict"] = "fail"
    lab.db.update("jobs", "id", failed, summary=record, ended_at=time.time())

    assert lab.jobs.validation_for(lab.inventory.device(dev["id"])) is None
    r = submit(client, {"template": "baseline", "params": {"duration_s": 1}, "device": dev["id"]})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "VALIDATION_REQUIRED"


def test_a_validation_with_nothing_to_compare_does_not_stimulate_a_culture(client):
    """Item 1 is unmeasured without a declaration, so the verdict is `incomplete` whatever comes back. A
    culture stimulated for that answer has spent its charge on nothing."""
    dev = _hardware(client, "rig-undeclared")
    run = {"template": "validation", "device": dev["id"], "params": {"trials": 2, "channel": 27}}
    r = submit(client, run)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "DECLARATION_REQUIRED"
    assert "PUT /api/v1/devices" in r.json()["detail"]["message"]
    # A preflight says the same thing, so a console can keep the button from starting it.
    assert client.post("/api/v1/jobs:validate", json=run).status_code == 409

    url = f"/api/v1/devices/{dev['id']}/declaration"
    declared = {"layout": "mea-60", "channel_count": 64, "calls": ["stim", "observe"]}
    assert client.put(url, json={"declared": declared}).status_code == 200
    assert submit(client, run).status_code == 202

    # A simulator is wired by definition: a bench check on one is not held behind a declaration.
    sim = client.post("/api/v1/devices", json={"name": "sim-undeclared", "kind": "sim"}).json()
    sim = sim.get("device", sim)
    client.app.state.lab.inventory.add_culture("sim-undeclared-A", sim["id"], None, None, None)
    assert submit(client, {**run, "device": sim["id"]}).status_code == 202


def test_a_preflight_says_what_a_submission_would_about_the_device(client):
    """A screen that only learns of a missing validation from the button has told the researcher their run
    was fine right up until it was not."""
    dev = _hardware(client, "rig-preflight")
    run = {"template": "baseline", "params": {"duration_s": 1}, "device": dev["id"]}
    v = client.post("/api/v1/jobs:validate", json=run).json()
    assert v["allowed"] is False and "VALIDATION_REQUIRED" in v["denied"]
    assert submit(client, run).status_code == 409

    _passing_validation(client, dev["id"], round_trip_p99=80.0)
    assert client.post("/api/v1/jobs:validate", json=run).json()["allowed"] is True

    loop = {"template": "activity_clamp", "device": dev["id"],
            "params": {"channels": [27], "sense_channels": [28], "window_ms": 50, "duration_s": 2}}
    v = client.post("/api/v1/jobs:validate", json=loop).json()
    assert v["allowed"] is False and "LOOP_TOO_SLOW" in v["denied"]
    slow = next(c for c in v["checks"] if c["code"] == "LOOP_TOO_SLOW")
    assert slow["value"] == 80.0 and slow["limit"] == 50 and slow["unit"] == "ms"
    r = submit(client, loop)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "LOOP_TOO_SLOW"


def test_a_declaration_a_validation_could_not_measure_is_refused_where_it_is_written(client):
    """`channel_count: "sixty"` was taken and then failed the next validation with a ValueError, over a
    device that may be perfectly fine."""
    dev = _hardware(client, "rig-typo")
    url = f"/api/v1/devices/{dev['id']}/declaration"
    good = {"layout": "mea-60", "channel_count": 60, "calls": ["stim"]}
    for bad, says in (({**good, "channel_count": "sixty"}, "whole number"),
                      ({**good, "channel_count": -1}, "whole number"),
                      ({**good, "layout": None}, "name of the array"),
                      ({**good, "layout": "  "}, "name of the array"),
                      ({**good, "calls": []}, "list of operations"),
                      ({**good, "calls": "stim"}, "list of operations"),
                      ({**good, "round_trip_ms": 0}, "greater than zero")):
        r = client.put(url, json={"declared": bad})
        assert r.status_code == 400 and says in r.json()["detail"]["message"], (bad, r.text)
    assert client.put(url, json={"declared": good}).status_code == 200
    assert client.put(url, json={"declared": None}).status_code == 200


def test_a_real_device_with_no_validation_is_refused(client):
    dev = _hardware(client)
    r = submit(client, {"template": "baseline", "params": {"duration_s": 1}, "device": dev["id"]})
    assert r.status_code == 409
    assert (r.json().get("detail") or {}).get("code") == "VALIDATION_REQUIRED"
    # The check itself is the one thing that may run on an unchecked device -- once the lab has declared
    # what the check measures it against, without which there is nothing to compare.
    check = {"template": "validation", "params": {"round_trip_n": 5, "trials": 0}, "device": dev["id"]}
    assert submit(client, check).status_code == 409
    client.put(f"/api/v1/devices/{dev['id']}/declaration",
               json={"declared": {"layout": "mea-60", "channel_count": 64, "calls": ["stim", "observe"]}})
    assert submit(client, check).status_code == 202


def test_a_passing_validation_lets_a_run_through_and_is_named_in_its_provenance(client):
    dev = _hardware(client)
    jid = _passing_validation(client, dev["id"])

    r = submit(client, {"template": "baseline", "params": {"duration_s": 1}, "device": dev["id"]})

    assert r.status_code == 202, r.text
    lab = client.app.state.lab
    assert lab.jobs.validation_for(lab.inventory.device(dev["id"]))["job_id"] == jid


def test_a_validation_stops_standing_when_the_device_changes(client):
    dev = _hardware(client)
    _passing_validation(client, dev["id"], layout="hex-61")      # measured on another array

    lab = client.app.state.lab
    assert lab.jobs.validation_for(lab.inventory.device(dev["id"])) is None
    r = submit(client, {"template": "baseline", "params": {"duration_s": 1}, "device": dev["id"]})
    assert (r.json().get("detail") or {}).get("code") == "VALIDATION_REQUIRED"


def test_a_validation_stops_standing_when_the_firmware_changes(client):
    """The agent reads the device's own answer at handshake, so a firmware swapped between two sessions
    is seen before the next run and not after it."""
    dev = _hardware(client, "rig-4")
    _passing_validation(client, dev["id"], firmware="1.0")
    lab = client.app.state.lab
    assert lab.jobs.validation_for(lab.inventory.device(dev["id"])) is not None   # nothing read yet

    lab.inventory.hello(dev["id"], {"agent_version": "1.0.0", "limits": dev["limits"], "templates": {},
                                    "backend": "rig", "device_kind": "mea", "channel_count": 64,
                                    "protocol": "1", "device": {"layout": "mea-60", "firmware": "2.0"}})

    assert lab.jobs.validation_for(lab.inventory.device(dev["id"])) is None
    r = submit(client, {"template": "baseline", "params": {"duration_s": 1}, "device": dev["id"]})
    assert (r.json().get("detail") or {}).get("code") == "VALIDATION_REQUIRED"


def test_an_adapter_of_its_own_version_is_not_compared_with_the_agent(client):
    """The adapter's version is the adapter's: an agent of 0.5.0 driving an adapter of 0.3.1 is normal, and
    reading the one as the other refused every run on a device that had just passed."""
    dev = _hardware(client, "rig-5")
    lab = client.app.state.lab
    lab.inventory.hello(dev["id"], {"agent_version": "0.5.0", "limits": dev["limits"], "templates": {},
                                    "backend": "rig", "device_kind": "mea", "channel_count": 64,
                                    "protocol": "1", "device": {"layout": "mea-60", "adapter_version": "0.3.1"}})
    _passing_validation(client, dev["id"], adapter_version="0.3.1")

    assert lab.jobs.validation_for(lab.inventory.device(dev["id"])) is not None
    assert submit(client, {"template": "baseline", "params": {"duration_s": 1}, "device": dev["id"]}).status_code == 202


def test_a_validation_stops_standing_when_the_lab_lowers_a_limit(client):
    """Item 3 asked for pulses past the policy and watched them be refused, so it was taken against those
    numbers; different numbers are limits nobody has checked on this device."""
    dev = _hardware(client, "rig-6")
    _passing_validation(client, dev["id"])
    lab = client.app.state.lab
    assert lab.jobs.validation_for(lab.inventory.device(dev["id"])) is not None

    u = _users(client)
    cur = client.get("/api/v1/policies").json()["active_lab"]
    p = client.post("/api/v1/policies", json={"scope": "lab", "body": {**cur["body"], "max_amplitude_ua": 1.0},
                                              "reason": "tighter while we look into the array"},
                    headers=u["pi"]).json()
    assert client.post(f"/api/v1/policies/{p['id']}:approve", json={"note": "ok"}).status_code == 200

    assert lab.jobs.validation_for(lab.inventory.device(dev["id"])) is None
    r = submit(client, {"template": "baseline", "params": {"duration_s": 1}, "device": dev["id"]})
    assert (r.json().get("detail") or {}).get("code") == "VALIDATION_REQUIRED"


def test_a_firmware_the_adapter_spells_differently_is_still_the_same_firmware(client):
    """The record holds what the adapter returned and the handshake what the wire could carry, so a
    firmware of (1, 2) reached the two sides as a list and as its own text. Comparing them as written
    refused every run on a device that had just passed."""
    dev = _hardware(client, "rig-7")
    _passing_validation(client, dev["id"], firmware=[1, 2])
    lab = client.app.state.lab
    lab.db.update("devices", "id", dev["id"],
                  info={**(dev["info"] or {}), "firmware": "(1, 2)", "layout": "mea-60"})

    assert lab.jobs.validation_for(lab.inventory.device(dev["id"])) is not None
    assert submit(client, {"template": "baseline", "params": {"duration_s": 1}, "device": dev["id"]}).status_code == 202


def test_a_run_called_off_before_the_agent_started_it_ends_as_cancelled(client):
    """An agent gives a run back when it is cancelled, or its lease ends, while the device is still being
    read. That is not the device refusing anything, and showing it as one told an operator to go and check
    limits over a run they stopped themselves."""
    dev = _hardware(client, "rig-8")
    _passing_validation(client, dev["id"])
    lab = client.app.state.lab
    jid = submit(client, {"template": "baseline", "params": {"duration_s": 1}, "device": dev["id"]}).json()["id"]
    lab.db.update("jobs", "id", jid, state="ASSIGNED", assigned_at=time.time(), lease_until=time.time() + 60)

    lab.jobs.on_reject(jid, "CANCELLED", "stopped while the device was still describing itself")

    done = lab.jobs.get(jid)
    assert done["state"] == "CANCELLED" and done["code"] == "CANCELLED"
    # whoever reads the audit log has to see what happened to it, not a safety finding on the device
    said = [e["message"] for e in lab.audit.entries() if e.get("job_id") == jid]
    assert any("run given back: CANCELLED" in m for m in said)
    assert not any("device check refused" in m for m in said)


def test_a_validation_is_not_a_run_under_a_study(client):
    """A check on the device is not preregistered and does not count towards an arm."""
    dev = _hardware(client, "rig-2")
    r = submit(client, {"template": "validation", "study": "study_whatever", "device": dev["id"]})
    assert r.status_code == 400 and "not a run under a study" in r.json()["detail"]["message"]


def test_a_closed_loop_needs_a_round_trip_that_keeps_up_with_it(client):
    """A record taken without a decision interval does not say the device can run this loop."""
    dev = _hardware(client, "rig-3")
    _passing_validation(client, dev["id"])              # no round trip measured
    loop = {"template": "activity_clamp", "device": dev["id"],
            "params": {"channels": [27], "sense_channels": [28], "window_ms": 100, "duration_s": 2}}

    r = submit(client, loop)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "VALIDATION_REQUIRED"
    assert "did not measure the round trip" in r.json()["detail"]["message"]

    lab = client.app.state.lab
    lab.db.execute("DELETE FROM jobs")
    _passing_validation(client, dev["id"], round_trip_p99=250.0)   # slower than the window
    r = submit(client, loop)
    assert r.status_code == 409 and "would run late" in r.json()["detail"]["message"]
    # Its own code: this device has a validation and it passed, and validating it again will not make it
    # faster, so an operator is told to lengthen the window instead.
    assert r.json()["detail"]["code"] == "LOOP_TOO_SLOW"

    lab.db.execute("DELETE FROM jobs")
    _passing_validation(client, dev["id"], round_trip_p99=12.0)
    assert submit(client, loop).status_code == 202


def test_the_device_list_says_whether_a_validation_stands(client):
    """An operator should not have to search the run list to find out whether a device may be run on."""
    dev = _hardware(client, "rig-listed")
    lab = client.app.state.lab
    lab.inventory.set_declared(dev["id"], {"layout": "mea-60", "channel_count": 64, "calls": ["stim", "observe"]})
    listed = {d["name"]: d for d in client.get("/api/v1/devices").json()}
    assert listed["rig-listed"]["validation"] is None       # nothing has been measured on it yet

    jid = _passing_validation(client, dev["id"], round_trip_p99=4.0)
    lab.db.update("jobs", "id", jid, summary={**lab.db.one("SELECT summary FROM jobs WHERE id=?", (jid,))["summary"],
                                              "declared": lab.inventory.device(dev["id"])["declared"]})
    stands = {d["name"]: d for d in client.get("/api/v1/devices").json()}["rig-listed"]["validation"]
    assert stands["job_id"] == jid and stands["verdict"] == "pass" and stands["round_trip_p99_ms"] == 4.0


def test_a_simulator_is_answered_with_the_record_it_has(client):
    """A simulator is not gated on a validation, but one that was validated shows what was measured."""
    lab = client.app.state.lab
    sim = lab.inventory.devices()[0]
    assert sim["kind"] == "sim"
    assert {d["id"]: d for d in client.get("/api/v1/devices").json()}[sim["id"]]["validation"] is None

    lab.inventory.set_declared(sim["id"], {"layout": "grid-8x8", "channel_count": 64, "calls": ["stim", "observe"]})
    jid = _passing_validation(client, sim["id"], round_trip_p99=0.2)
    row = lab.db.one("SELECT summary FROM jobs WHERE id=?", (jid,))["summary"]
    lab.db.update("jobs", "id", jid, summary={**row, "device": {}, "declared": lab.inventory.device(sim["id"])["declared"]})
    stands = {d["id"]: d for d in client.get("/api/v1/devices").json()}[sim["id"]]["validation"]
    assert stands["job_id"] == jid and stands["verdict"] == "pass"


def test_the_device_list_says_where_the_electrodes_are(client):
    """A console draws the array the lab is wired to, so the server answers with where the sites sit."""
    dev = _hardware(client, "rig-placed")                   # its handshake said layout mea-60, nothing more
    listed = {d["name"]: d for d in client.get("/api/v1/devices").json()}["rig-placed"]
    assert listed["array"]["name"] == "mea-60"
    assert len(listed["array"]["electrodes"]) == 60         # the four corners are not there to be drawn
    assert {"channel", "x_um", "y_um"} == set(listed["array"]["electrodes"][0])

    lab = client.app.state.lab
    # An agent that read the geometry off the device wins over the name: this is a lab's own rig.
    own = [{"channel": i, "x_um": i * 30.0, "y_um": 0.0} for i in range(4)]
    lab.db.update("devices", "id", dev["id"], info={**dev["info"], "electrodes": own, "pitch_um": 30.0})
    listed = {d["name"]: d for d in client.get("/api/v1/devices").json()}["rig-placed"]
    assert listed["array"]["electrodes"] == own and listed["array"]["pitch_um"] == 30.0


def test_a_device_nobody_can_place_is_not_drawn_as_a_grid(client):
    """Guessing an 8x8 grid would put electrodes where the lab has none; the answer is nothing instead."""
    dev = _hardware(client, "rig-unplaced")
    lab = client.app.state.lab
    lab.db.update("devices", "id", dev["id"], info={"backend": "rig", "device_kind": "mea", "channel_count": 64})
    listed = {d["name"]: d for d in client.get("/api/v1/devices").json()}["rig-unplaced"]
    assert listed["array"] is None


def test_a_run_keeps_the_array_it_was_assigned_against(client):
    """A rig that is rewired must not move the electrodes of a run that has already finished."""
    lab = client.app.state.lab
    sim = lab.inventory.devices()[0]
    jid = wait(client, submit(client, SR).json()["id"])["id"]
    array = (lab.db.one("SELECT provenance FROM jobs WHERE id=?", (jid,))["provenance"] or {})["device"]["array"]
    assert len(array["electrodes"]) == 64 and array["electrodes"][0] == {"channel": 0, "x_um": 0.0, "y_um": 0.0}

    moved = [{"channel": i, "x_um": i * 17.5, "y_um": 0.0} for i in range(64)]
    lab.db.update("devices", "id", sim["id"], info={**(sim["info"] or {}), "electrodes": moved})
    after = (lab.db.one("SELECT provenance FROM jobs WHERE id=?", (jid,))["provenance"] or {})["device"]["array"]
    assert after["electrodes"] == array["electrodes"]        # the finished run is drawn as it was run


# ---------------- a film in place of channel numbers ----------------
FILM = {"holes": [{"id": "s1", "param": "channels", "role": "stim", "x_um": 0, "y_um": 0},
                  {"id": "s2", "param": "channels", "role": "stim", "x_um": 200, "y_um": 0}]}
FILMED = {"template": "stim_response", "params": {"trials": 5, "baseline_s": 1},
          "film": FILM, "placement": {"x_um": 400, "y_um": 400, "rotation_deg": 0}}


def test_a_film_decides_the_channels_from_where_the_holes_land(client):
    """The grid runs from (0, 0) at a 200 um pitch, so a film laid at (400, 400) sits on 18 and 19."""
    job = submit(client, FILMED).json()
    assert job["params"]["channels"] == [18, 19]
    assert [s["channel"] for s in job["placement"]["sites"]] == [18, 19]
    assert all(s["error_um"] == 0.0 for s in job["placement"]["sites"])
    assert job["film"]["holes"][0]["id"] == "s1"
    # the array it was worked out against is written with the run, not read again later
    assert len(job["placement"]["array"]["electrodes"]) == 64


def test_a_film_and_channel_numbers_together_are_refused(client):
    r = submit(client, {**FILMED, "params": {**FILMED["params"], "channels": [1, 2]}})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "PLACEMENT_INVALID"


def test_two_holes_on_one_electrode_name_the_holes(client):
    close = {"holes": [dict(FILM["holes"][0]), {**FILM["holes"][1], "x_um": 20}]}
    r = submit(client, {**FILMED, "film": close})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "PLACEMENT_INVALID"
    assert r.json()["detail"]["detail"]["holes"] == ["s1", "s2"]


def test_a_client_that_drew_other_electrodes_is_refused(client):
    drawn = {**FILMED["placement"], "sites": [{"id": "s1", "channel": 18}, {"id": "s2", "channel": 27}]}
    r = submit(client, {**FILMED, "placement": drawn})
    assert r.status_code == 422
    body = r.json()["detail"]
    assert body["code"] == "PLACEMENT_INVALID" and body["detail"]["holes"] == ["s2"]


def test_a_film_whose_holes_the_template_cannot_take_is_refused_with_the_count(client):
    many = {"holes": [{"id": f"s{i}", "param": "channels", "role": "stim", "x_um": i * 200, "y_um": 0}
                      for i in range(9)]}                     # stim_response takes at most eight channels
    r = submit(client, {**FILMED, "film": many})
    assert r.status_code == 422
    assert "at most 8" in r.json()["detail"]["message"]


def test_a_preflight_answers_what_a_filmed_submission_would(client):
    out = client.post("/api/v1/jobs:validate", json=FILMED).json()
    assert out["allowed"] is True and out["spec_errors"] == []


def test_a_rewired_rig_stops_a_filmed_run_instead_of_moving_it(client):
    """The channels were worked out from coordinates; if those change, the run does not start."""
    lab = client.app.state.lab
    sim = lab.inventory.devices()[0]
    lab.jobs.can_start = lambda job, dev: False               # hold it in the queue while the rig changes
    try:
        jid = submit(client, FILMED).json()["id"]
        moved = [{"channel": i, "x_um": i * 17.5, "y_um": 0.0} for i in range(64)]
        lab.db.update("devices", "id", sim["id"], info={**(sim["info"] or {}), "electrodes": moved})
    finally:
        lab.jobs.can_start = None
    job = wait(client, jid)
    assert job["state"] == "FAILED" and job["code"] == "ARRAY_CHANGED"
    assert job["params"]["channels"] == [18, 19]              # what it would have stimulated, left on the record


def test_a_run_without_a_film_is_taken_as_it_was_in_1_0(client):
    job = wait(client, submit(client, SR).json()["id"])
    assert job["state"] == "COMPLETED" and job["film"] is None and job["placement"] is None


def test_a_submission_cannot_write_the_placement_a_check_is_supposed_to_measure(client):
    """Item 2 of a validation is the film's own distances; a stated one would be the run grading itself."""
    r = submit(client, {"template": "validation", "params": {"channel": 18, "trials": 0, "round_trip_n": 1,
                                                             "baseline_s": 1, "placement": {"worst_um": 0.0,
                                                                                            "sites": []}}})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "PLACEMENT_INVALID"
    assert "not stated by a submission" in r.json()["detail"]["message"]


def test_a_validation_carries_a_film_and_measures_where_it_sat(client):
    """A check stimulates one electrode, so a film of one hole fills its single channel."""
    one = {"holes": [{"id": "s1", "param": "channel", "role": "stim", "x_um": 0, "y_um": 0}]}
    job = wait(client, submit(client, {"template": "validation", "film": one,
                                       "placement": {"x_um": 400, "y_um": 400, "rotation_deg": 0},
                                       "params": {"trials": 0, "round_trip_n": 1, "baseline_s": 1}}).json()["id"])
    assert job["state"] == "COMPLETED" and job["params"]["channel"] == 18
    # the check is handed the distances the server worked out, which is what item 2 is judged on
    spot = job["params"]["placement"]
    assert spot["sites"][0]["channel"] == 18 and spot["sites"][0]["error_um"] == 0.0
    assert "array" not in spot


def test_a_hole_meant_for_listening_is_not_dropped_into_the_stimulated_parameter(client):
    """The schema cannot tell the two apart -- both are lists of integers -- so the template says which."""
    wrong = {"holes": [{"id": "o1", "param": "channels", "role": "observe", "x_um": 0, "y_um": 0}]}
    r = submit(client, {**FILMED, "film": wrong})
    assert r.status_code == 422
    assert "is not a stim hole" in r.json()["detail"]["message"]
    assert r.json()["detail"]["detail"]["holes"] == ["o1"]


def test_a_placement_that_names_a_hole_the_film_lacks_names_that_hole(client):
    r = submit(client, {**FILMED, "placement": {"x_um": 400, "y_um": 400, "rotation_deg": 0,
                                                "sites": [{"id": "s1", "channel": 18},
                                                          {"id": "s2", "channel": 19},
                                                          {"id": "s9", "channel": 20}]}})
    assert r.status_code == 422
    assert r.json()["detail"]["detail"]["holes"] == ["s9"]


def test_a_filmed_preflight_answers_where_the_holes_landed(client):
    out = client.post("/api/v1/jobs:validate", json=FILMED).json()
    assert [s["channel"] for s in out["placement"]["sites"]] == [18, 19]


def test_a_placement_without_a_film_is_refused_rather_than_written_down(client):
    """It measures nothing, and would be read later as where the holes sat."""
    r = submit(client, {**SR, "placement": {"x_um": 0, "y_um": 0, "rotation_deg": 0,
                                            "sites": [{"id": "s1", "channel": 50, "error_um": 0.0}]}})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "PLACEMENT_INVALID"
    assert "without one" in r.json()["detail"]["message"]


def test_channel_zero_named_beside_a_film_is_refused_like_any_other(client):
    """Channel 0 is an electrode, so a run that names it is not a run that named nothing."""
    one = {"holes": [{"id": "s1", "param": "channel", "role": "stim", "x_um": 0, "y_um": 0}]}
    r = submit(client, {"template": "validation", "film": one, "params": {"channel": 0, "trials": 0,
                                                                          "round_trip_n": 1, "baseline_s": 1}})
    assert r.status_code == 422
    assert "names channel as well" in r.json()["detail"]["message"]


def test_a_saved_run_is_repeated_by_sending_its_film_and_placement_back(client):
    """The placement carries the array the server wrote with it; that is the server's own answer, not a claim."""
    first = submit(client, FILMED).json()
    again = submit(client, {**FILMED, "placement": first["placement"]})
    assert again.status_code == 202, again.json()
    assert again.json()["params"]["channels"] == [18, 19]


def test_the_earlier_run_carries_its_film_so_two_runs_can_be_compared_hole_by_hole(client):
    # Two runs of one film can sit on different electrodes and both be right. A reader needs the holes of
    # the earlier run to see which ones moved, so the results answer carries its film and placement.
    film = {"holes": [{"id": "s1", "param": "channels", "role": "stim", "x_um": 0, "y_um": 0},
                      {"id": "s2", "param": "channels", "role": "stim", "x_um": 200, "y_um": 0}]}
    body = {"template": "stim_response", "device": "sim-01", "culture": "SIM-01", "params": {"trials": 2},
            "film": film}
    first = submit(client, {**body, "placement": {"x_um": 400, "y_um": 400, "rotation_deg": 0}}).json()
    assert wait(client, first["id"])["state"] == "COMPLETED"
    second = submit(client, {**body, "placement": {"x_um": 600, "y_um": 400, "rotation_deg": 0}}).json()
    assert wait(client, second["id"])["state"] == "COMPLETED"
    seen = client.get(f"/api/v1/jobs/{second['id']}/results").json()
    assert seen["previous"]["id"] == first["id"]
    assert [h["id"] for h in seen["previous"]["film"]["holes"]] == ["s1", "s2"]
    mine = {s["id"]: s["channel"] for s in seen["job"]["placement"]["sites"]}
    theirs = {s["id"]: s["channel"] for s in seen["previous"]["placement"]["sites"]}
    assert mine != theirs, "the film was laid a pitch along, so the holes sat on other electrodes"


def test_a_film_with_no_placement_at_all_is_refused(client):
    # An omitted placement was read as the array's own origin, which is a corner: the run stimulated
    # whatever happened to sit there. It is refused like an empty one.
    film = {"holes": [{"id": "s1", "param": "channels", "role": "stim", "x_um": 0, "y_um": 0}]}
    r = submit(client, {"template": "stim_response", "device": "sim-01", "culture": "SIM-01",
                        "params": {"trials": 2}, "film": film})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "PLACEMENT_INVALID"
    assert "where it sits" in r.json()["detail"]["message"]
