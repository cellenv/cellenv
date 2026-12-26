"""Preregistration and control arms: what a study fixes, how arms are allocated, and what happens to
a run that would depart from the plan."""
import json
import random
import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cellenv_server.core.config import Settings
from cellenv_server.main import create_app
from cellenv_server.services.studies import protocol_digest

ROOT = Path(__file__).resolve().parents[3]
LAB_POLICY = ROOT / "examples/policies/lab-policy.example.json"

PREREG = {
    "title": "Does a longer rest between trials raise the evoked response?",
    "question": "Does a 400 ms inter-trial interval evoke more spikes than 200 ms on the same culture?",
    "hypothesis": "The 400 ms arm evokes at least 20% more spikes per trial than the control.",
    "template": "stim_response",
    "params": {"channels": [27, 28], "trials": 4, "baseline_s": 1},
    "arms": [{"name": "control", "params": {"iti_s": 0.2}, "planned_n": 2},
             {"name": "long_rest", "params": {"iti_s": 0.4}, "planned_n": 2}],
    "control": "control",
}


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(Settings(data_dir=tmp_path / "data", policy_file=LAB_POLICY, log_format="text"))) as c:
        yield c


def register(c, **over):
    return c.post("/api/v1/studies", json={**PREREG, **over})


def submit(c, body):
    return c.post("/api/v1/jobs", json=body, headers={"Idempotency-Key": uuid.uuid4().hex})


# ---------------- registering ----------------
def test_a_study_is_registered_with_its_protocol_fixed_in_a_digest(client):
    r = register(client)
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["status"] == "open" and s["template_version"] and s["planned"] == 4 and s["assigned"] == 0
    assert [a["name"] for a in s["arms"]] == ["control", "long_rest"]
    assert [a["is_control"] for a in s["arms"]] == [True, False]
    assert s["digest"] == protocol_digest({"template": "stim_response", "template_version": s["template_version"],
                                           "params": PREREG["params"], "arms": s["arms"] and [
                                               {"name": a["name"], "params": a["params"], "planned_n": a["planned_n"]}
                                               for a in s["arms"]], "control": "control"})
    assert client.get("/api/v1/studies").json()[0]["id"] == s["id"]


def test_registering_says_what_is_wrong_instead_of_storing_it(client):
    assert register(client, template="no_such_template").status_code == 404
    assert register(client, control="placebo").status_code == 400
    two_the_same = [dict(PREREG["arms"][0]), dict(PREREG["arms"][0])]
    assert register(client, arms=two_the_same).status_code == 400
    # an arm cannot quietly change what the protocol fixes for every arm
    clashing = [{"name": "control", "params": {"trials": 9}, "planned_n": 2}, PREREG["arms"][1]]
    assert register(client, arms=clashing).status_code == 400
    # nor can a study register runs the template itself would refuse
    impossible = [{"name": "control", "params": {"iti_s": -1}, "planned_n": 2}, PREREG["arms"][1]]
    r = register(client, arms=impossible)
    assert r.status_code == 422 and r.json()["detail"]["code"] == "SPEC_INVALID"
    assert client.get("/api/v1/studies").json() == []


def test_the_registration_is_in_the_audit_log_before_any_run(client):
    s = register(client).json()
    entries = client.get("/api/v1/audit", params={"stage": "study"}).json()["items"]
    assert len(entries) == 1
    assert entries[0]["decision"] == "record" and entries[0]["data"]["digest"] == s["digest"]
    assert "4 runs planned" in entries[0]["message"]


# ---------------- allocation ----------------
def test_the_server_gives_a_run_its_arm_and_balances_over_the_arms(client):
    s = register(client).json()
    arms = []
    for _ in range(4):
        job = submit(client, {"study": s["id"], "template": "stim_response"})
        assert job.status_code == 202, job.text
        body = job.json()
        assert body["study_id"] == s["id"] and body["arm"]
        arms.append(body["arm"])
    assert sorted(arms) == ["control", "control", "long_rest", "long_rest"]
    view = client.get(f"/api/v1/studies/{s['id']}").json()
    assert view["assigned"] == 4 and {a["name"]: a["assigned"] for a in view["arms"]} == {"control": 2, "long_rest": 2}
    assert [r["arm"] for r in view["runs"]] and len(view["runs"]) == 4


def test_the_arm_decides_the_parameters_of_the_run(client):
    s = register(client).json()
    job = submit(client, {"study": s["id"], "template": "stim_response", "arm": "long_rest"}).json()
    assert job["arm"] == "long_rest"
    assert job["params"] == {**PREREG["params"], "iti_s": 0.4}
    assert job["template"] == "stim_response" and job["state"] in ("QUEUED", "ASSIGNED", "RUNNING", "COMPLETED")


def test_allocation_is_drawn_among_the_arms_that_are_furthest_behind(client):
    """Which arm comes next cannot be worked out from the ones before it: among the arms with the
    fewest runs it is a draw. Over many studies both orders turn up."""
    app_studies = client.app.state.lab.studies
    app_studies.rng = random.Random(7)
    firsts = set()
    for i in range(12):
        s = register(client, title=f"study {i}").json()
        firsts.add(app_studies.allocate(app_studies.get(s["id"]))["name"])
    assert firsts == {"control", "long_rest"}


def test_a_study_takes_no_more_runs_than_it_planned_for(client):
    s = register(client, arms=[{"name": "control", "params": {"iti_s": 0.2}, "planned_n": 1},
                               {"name": "long_rest", "params": {"iti_s": 0.4}, "planned_n": 1}]).json()
    assert submit(client, {"study": s["id"], "template": "stim_response"}).status_code == 202
    assert submit(client, {"study": s["id"], "template": "stim_response"}).status_code == 202
    r = submit(client, {"study": s["id"], "template": "stim_response"})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "STUDY_COMPLETE"


# ---------------- deviations ----------------
@pytest.mark.parametrize("req, code", [
    ({"params": {"trials": 9}}, "STUDY_MISMATCH"),            # a parameter the protocol fixed
    ({"params": {"iti_s": 0.9}}, "STUDY_MISMATCH"),           # a parameter an arm fixed
    ({"template": "baseline"}, "STUDY_MISMATCH"),             # another template entirely
])
def test_a_run_that_would_depart_from_the_plan_is_refused_and_recorded(client, req, code):
    s = register(client).json()
    r = submit(client, {"study": s["id"], "template": "stim_response", **req})
    assert r.status_code == 409 and r.json()["detail"]["code"] == code
    assert client.get("/api/v1/jobs").json() == []
    denied = [e for e in client.get("/api/v1/audit", params={"stage": "study"}).json()["items"]
              if e["decision"] == "deny"]
    assert len(denied) == 1 and denied[0]["code"] == code


def test_a_closed_study_takes_no_more_runs_and_keeps_what_it_has(client):
    s = register(client).json()
    submit(client, {"study": s["id"], "template": "stim_response"})
    closed = client.post(f"/api/v1/studies/{s['id']}:close", json={"note": "the culture was retired"}).json()
    assert closed["status"] == "closed" and closed["close_note"] == "the culture was retired"
    assert closed["assigned"] == 1 and closed["digest"] == s["digest"]
    r = submit(client, {"study": s["id"], "template": "stim_response"})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "STUDY_CLOSED"
    assert client.post(f"/api/v1/studies/{s['id']}:close", json={"note": "again"}).status_code == 409
    assert client.get(f"/api/v1/studies/{s['id']}").json()["runs"][0]["arm"]


def test_a_run_outside_a_study_cannot_name_an_arm(client):
    r = submit(client, {"template": "stim_response", "params": PREREG["params"], "arm": "control"})
    assert r.status_code == 400
    assert submit(client, {"study": "study_nope", "template": "stim_response"}).status_code == 404


def test_an_unknown_arm_is_refused(client):
    s = register(client).json()
    r = submit(client, {"study": s["id"], "template": "stim_response", "arm": "placebo"})
    assert r.status_code == 400


def test_a_finished_run_counts_for_its_arm_and_carries_the_study_in_its_provenance(client):
    s = register(client).json()
    job = submit(client, {"study": s["id"], "template": "stim_response", "arm": "control"}).json()
    end = time.time() + 60
    while time.time() < end:
        job = client.get(f"/api/v1/jobs/{job['id']}").json()
        if job["state"] in ("COMPLETED", "FAILED", "REJECTED", "CANCELLED"):
            break
        time.sleep(0.05)
    assert job["state"] == "COMPLETED", job.get("error")
    assert job["provenance"]["study"] == {"id": s["id"], "arm": "control", "digest": s["digest"]}
    arms = {a["name"]: a for a in client.get(f"/api/v1/studies/{s['id']}").json()["arms"]}
    assert arms["control"]["completed"] == 1 and arms["control"]["remaining"] == 1
    assert arms["long_rest"]["completed"] == 0


def test_the_finished_runs_of_a_study_come_out_as_one_zip_of_tables(client):
    import io
    import zipfile

    s = register(client).json()
    job = submit(client, {"study": s["id"], "template": "stim_response", "arm": "control"}).json()
    end = time.time() + 60
    while time.time() < end:
        job = client.get(f"/api/v1/jobs/{job['id']}").json()
        if job["state"] in ("COMPLETED", "FAILED", "REJECTED", "CANCELLED"):
            break
        time.sleep(0.05)
    assert job["state"] == "COMPLETED", job.get("error")

    r = client.get(f"/api/v1/studies/{s['id']}/lake", params={"format": "csv"})
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        assert sorted(z.namelist()) == ["channels.csv", "lake.json", "runs.csv", "study.json", "trials.csv"]
        runs = z.read("runs.csv").decode().splitlines()
        assert runs[0].startswith("run_id,state,template")
        assert len(runs) == 2 and f",{s['id']},control," in runs[1]
        assert json.loads(z.read("study.json"))["digest"] == s["digest"]
        assert json.loads(z.read("lake.json"))["runs"] == 1
    exported = [e for e in client.get("/api/v1/audit", params={"stage": "study"}).json()["items"]
                if "exported" in e["message"]]
    assert len(exported) == 1 and exported[0]["data"]["runs"] == 1


def test_a_study_with_no_finished_run_says_so_instead_of_an_empty_zip(client):
    s = register(client).json()
    r = client.get(f"/api/v1/studies/{s['id']}/lake")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "STUDY_EMPTY"
    assert client.get("/api/v1/studies/study_nope/lake").status_code == 404
    assert client.get(f"/api/v1/studies/{s['id']}/lake", params={"format": "arrow"}).status_code == 422


def _finish(c, s, arm):
    job = submit(c, {"study": s["id"], "template": "stim_response", "arm": arm}).json()
    end = time.time() + 90
    while time.time() < end:
        job = c.get(f"/api/v1/jobs/{job['id']}").json()
        if job["state"] in ("COMPLETED", "FAILED", "REJECTED", "CANCELLED"):
            break
        time.sleep(0.05)
    assert job["state"] == "COMPLETED", job.get("error")
    return job


def test_the_arms_are_compared_with_the_culture_as_a_random_effect(client):
    s = register(client).json()
    for arm in ("control", "long_rest", "control", "long_rest"):
        _finish(client, s, arm)

    r = client.get(f"/api/v1/studies/{s['id']}/analysis")
    assert r.status_code == 200, r.text
    fit = r.json()
    assert fit["spec"] == "cellenv-mixed/1"
    assert fit["response"] == "mean_evoked_spikes_per_trial" and fit["group"] == "culture_id"
    assert fit["reference"] == "control" and fit["levels"] == ["control", "long_rest"]
    assert fit["n"] == 4 and fit["study"] == {"id": s["id"], "title": PREREG["title"],
                                              "digest": s["digest"], "runs": 4}
    assert [c["name"] for c in fit["contrasts"]] == ["long_rest - control"]
    diff = fit["contrasts"][0]
    # The simulator is deterministic, so both runs of an arm record the same number: the fit keeps the
    # estimate and says plainly that there is no spread to put an interval or a p-value on.
    assert diff["estimate"] is not None and diff["df"] >= 1
    assert (diff["ci_low"] is None) == (diff["p"] is None)
    if diff["p"] is None:
        assert any(n["code"] == "no_spread" for n in fit["notes"])
    else:
        assert diff["ci_low"] <= diff["estimate"] <= diff["ci_high"]
    # Every run of this study is on the lab's one culture, which the fit says rather than passing over.
    assert fit["groups"] == 1 and fit["group_term"] is False
    assert fit["icc"] is None and fit["sigma_u"] is None     # one culture: not estimated, which is not zero
    assert any(n["code"] == "one_group" for n in fit["notes"])
    # A response column no run recorded is refused, not answered with an empty model.
    bad = client.get(f"/api/v1/studies/{s['id']}/analysis", params={"response": "nope"})
    assert bad.status_code == 422 and bad.json()["detail"]["code"] == "ANALYSIS_UNAVAILABLE"


def test_a_study_with_nothing_finished_cannot_be_analysed(client):
    s = register(client).json()
    r = client.get(f"/api/v1/studies/{s['id']}/analysis")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "STUDY_EMPTY"
    assert client.get("/api/v1/studies/study_nope/analysis").status_code == 404
