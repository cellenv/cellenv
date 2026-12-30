"""Preregistration and control arms: what a study fixes, how arms are allocated, and what happens to
a run that would depart from the plan."""
import datetime
import json
import random
import sqlite3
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


# ---------------- the ethics approval a study runs under ----------------
def _approval(**over) -> dict:
    today = datetime.date.today()
    return {"authority": "University of Seoul IRB", "protocol_id": "UOS-2026-117",
            "approved_on": str(today - datetime.timedelta(days=30)),
            "expires_on": str(today + datetime.timedelta(days=60)),
            "scope_note": "Stimulation of commercially sourced iPSC-derived cultures", **over}


def test_a_study_records_the_approval_it_runs_under_and_fixes_it_in_the_digest(client):
    a = _approval()
    s = register(client, approval=a).json()
    assert s["approval"]["protocol_id"] == "UOS-2026-117" and s["approval"]["authority"] == a["authority"]
    assert s["approval"]["expired"] is False and s["approval"]["days_left"] == 60
    # The number is part of what registration fixes, so it cannot be put on or changed afterwards.
    assert s["digest"] != register(client, title="Same protocol, no approval").json()["digest"]
    entry = next(e for e in client.get("/api/v1/audit", params={"stage": "study"}).json()["items"]
                 if e["data"].get("study") == s["id"])
    assert entry["data"]["approval"] == "UOS-2026-117" and "UOS-2026-117" in entry["message"]


def test_the_days_left_are_counted_in_the_lab_s_own_calendar_not_in_utc(monkeypatch):
    """A board writes its dates in the lab's calendar. Counting from the UTC date would read one day too
    many all evening in Seoul, and would keep taking runs under an approval that ran out the night before.

    The clock is pinned to Seoul here rather than left to the machine, so the test fails on a UTC runner
    too: the instant is one where the two calendars disagree."""
    import time as time_mod
    monkeypatch.setenv("TZ", "Asia/Seoul")
    time_mod.tzset()
    try:
        from cellenv_server.services.studies import approval_state
        # 2027-02-28 17:00 UTC is 2027-03-01 02:00 in Seoul: the lab's day is already the first of March.
        instant = datetime.datetime(2027, 2, 28, 17, 0, tzinfo=datetime.UTC).timestamp()
        assert datetime.date.fromtimestamp(instant) == datetime.date(2027, 3, 1)
        a = {"authority": "board", "protocol_id": "P-1", "approved_on": "2026-01-01", "expires_on": "2027-02-28"}
        state = approval_state(a, now=instant)
        assert state["expired"] is True and state["days_left"] == -1     # UTC would say 0 and not expired
        march = approval_state({**a, "expires_on": "2027-03-31"}, now=instant)
        assert march["expired"] is False and march["days_left"] == 30    # UTC would say 31
    finally:
        monkeypatch.undo()
        time_mod.tzset()


def test_an_approval_that_has_run_out_cannot_be_registered(client):
    gone = _approval(approved_on="2024-01-01", expires_on="2025-01-01")
    r = register(client, approval=gone)
    assert r.status_code == 400 and r.json()["detail"]["code"] == "APPROVAL_EXPIRED"
    # Dates the wrong way round are refused too, before anything is stored.
    back = _approval(approved_on=str(datetime.date.today()), expires_on=str(datetime.date.today() - datetime.timedelta(days=1)))
    assert register(client, approval=back).status_code == 400
    assert client.get("/api/v1/studies").json() == []


def test_an_approval_that_runs_out_stops_new_runs_and_leaves_the_finished_ones_alone(client, tmp_path):
    s = register(client, approval=_approval()).json()
    assert submit(client, {"study": s["id"], "template": "stim_response"}).status_code == 202
    # The board's approval runs out while the study is open: the record is what the board decided, so it
    # is changed where the lab's record of it lives, not through the API.
    db = sqlite3.connect(tmp_path / "data/cellenv.db")
    gone = json.dumps({**_approval(), "expires_on": "2025-06-30"})
    db.execute("UPDATE studies SET approval=? WHERE id=?", (gone, s["id"]))
    db.commit()
    db.close()
    r = submit(client, {"study": s["id"], "template": "stim_response"})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "APPROVAL_EXPIRED"
    assert "2025-06-30" in r.json()["detail"]["message"]
    view = client.get(f"/api/v1/studies/{s['id']}").json()
    assert view["approval"]["expired"] is True and view["approval"]["days_left"] < 0
    assert view["assigned"] == 1                      # the run given an arm before it ran out keeps it
    denied = [e for e in client.get("/api/v1/audit", params={"stage": "study"}).json()["items"]
              if e["decision"] == "deny"]
    assert denied and denied[0]["code"] == "APPROVAL_EXPIRED"


def test_a_lab_can_require_an_approval_on_every_study(tmp_path):
    settings = Settings(data_dir=tmp_path / "data", policy_file=LAB_POLICY, log_format="text",
                        require_approval=True)
    with TestClient(create_app(settings)) as c:
        r = register(c)
        assert r.status_code == 400 and r.json()["detail"]["code"] == "APPROVAL_REQUIRED"
        assert register(c, approval=_approval()).status_code == 201


def test_the_exported_tables_say_which_approval_the_runs_were_carried_out_under(client):
    import csv as csv_mod
    import io
    import zipfile

    s = register(client, approval=_approval()).json()
    job = submit(client, {"study": s["id"], "template": "stim_response", "arm": "control"}).json()
    end = time.time() + 60
    while time.time() < end:
        job = client.get(f"/api/v1/jobs/{job['id']}").json()
        if job["state"] in ("COMPLETED", "FAILED", "REJECTED", "CANCELLED"):
            break
        time.sleep(0.05)
    assert job["state"] == "COMPLETED", job.get("error")
    with zipfile.ZipFile(io.BytesIO(client.get(f"/api/v1/studies/{s['id']}/lake",
                                               params={"format": "csv"}).content)) as z:
        row = next(iter(csv_mod.DictReader(io.StringIO(z.read("runs.csv").decode()))))
        assert row["approval_protocol_id"] == "UOS-2026-117"
        assert row["approval_authority"] == "University of Seoul IRB"
        assert json.loads(z.read("study.json"))["approval"]["protocol_id"] == "UOS-2026-117"


def test_every_study_form_in_examples_registers_once_its_placeholders_are_filled_in(client):
    """The forms under examples/studies are the ones a lab starts from, so each has to be a study the
    server accepts -- every field but the ones only a lab can fill in."""
    forms = sorted((ROOT / "examples/studies").glob("*.json"))
    assert [f.name for f in forms] == ["amplitude-dose-response.json", "counting-window.json",
                                       "rest-interval.json"]
    for f in forms:
        body = json.loads(f.read_text())
        # What the file leaves for the lab is left in angle brackets, and nothing else is.
        placeholders = [v for v in body["approval"].values() if str(v).startswith("<")]
        assert len(placeholders) == len(body["approval"]), f"{f.name}: the approval is filled in already"
        assert "<" not in json.dumps({k: v for k, v in body.items() if k != "approval"}), f.name
        r = register(client, **{**body, "approval": _approval()})
        assert r.status_code == 201, f"{f.name}: {r.text}"
        s = r.json()
        assert s["control"] in [a["name"] for a in s["arms"]] and s["planned"] >= 20
        assert s["approval"]["protocol_id"] == "UOS-2026-117"


def test_a_run_that_turns_out_to_be_a_replay_leaves_the_study(client, monkeypatch):
    """A device that never connected cannot be checked at submission; its result still has to be."""
    monkeypatch.setattr("cellenv.runner._device_record",
                        lambda device: {"backend": "replay", "channel_count": 64,
                                        "source": "recording.npz"})
    s = register(client).json()
    job = submit(client, {"study": s["id"], "template": "stim_response", "arm": "control"}).json()
    end = time.time() + 60
    while time.time() < end:
        job = client.get(f"/api/v1/jobs/{job['id']}").json()
        if job["state"] in ("COMPLETED", "FAILED", "REJECTED", "CANCELLED"):
            break
        time.sleep(0.05)

    assert job["state"] == "COMPLETED", job.get("error")      # the data is kept
    assert "study" not in job["provenance"]                   # and it is not an arm of the study
    arms = {a["name"]: a for a in client.get(f"/api/v1/studies/{s['id']}").json()["arms"]}
    assert arms["control"]["completed"] == 0
    denied = client.get("/api/v1/audit", params={"decision": "deny"}).json()["items"]
    assert any(e["code"] == "REPLAY_DEVICE" for e in denied)


# ---------------- a study that registers a film instead of channel numbers ----------------
FILM = {"holes": [{"id": "s1", "param": "channels", "role": "stim", "x_um": 0, "y_um": 0},
                  {"id": "s2", "param": "channels", "role": "stim", "x_um": 200, "y_um": 0}]}
FILMED = {**PREREG, "params": {k: v for k, v in PREREG["params"].items() if k != "channels"}, "film": FILM}


def filmed_run(client, sid, **over):
    return submit(client, {"study": sid, "template": "stim_response", "device": "sim-01", "culture": "SIM-01",
                           "placement": {"x_um": 400, "y_um": 400, "rotation_deg": 0}, **over})


def test_a_study_registers_a_film_so_the_plan_runs_on_another_array(client):
    sid = register(client, **FILMED).json()["id"]
    job = filmed_run(client, sid).json()
    assert job["params"]["channels"] == [18, 19]        # the holes decided them, not the registration
    assert [h["id"] for h in job["film"]["holes"]] == ["s1", "s2"]
    assert job["study_id"] == sid


def test_the_whole_film_may_be_moved_and_turned_because_the_geometry_is_the_same(client):
    sid = register(client, **FILMED).json()["id"]
    one = filmed_run(client, sid, placement={"x_um": 400, "y_um": 400, "rotation_deg": 0}).json()
    two = filmed_run(client, sid, placement={"x_um": 800, "y_um": 600, "rotation_deg": 90}).json()
    assert one["params"]["channels"] != two["params"]["channels"]     # other electrodes
    assert two["state"] != "REJECTED"                                 # and no deviation


def test_moving_one_hole_away_from_the_rest_is_a_deviation(client):
    sid = register(client, **FILMED).json()["id"]
    r = filmed_run(client, sid, placement={"x_um": 400, "y_um": 400, "rotation_deg": 0,
                                           "moved": {"s2": {"dx_um": 200, "dy_um": 0}}})
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "STUDY_MISMATCH"
    assert "s2" in r.json()["detail"]["message"]


def test_another_film_is_a_deviation(client):
    sid = register(client, **FILMED).json()["id"]
    other = {"holes": [{**FILM["holes"][0]}, {**FILM["holes"][1], "x_um": 400}]}
    r = filmed_run(client, sid, film=other)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "STUDY_MISMATCH"


def test_the_same_film_submitted_again_is_not_a_deviation(client):
    sid = register(client, **FILMED).json()["id"]
    assert filmed_run(client, sid, film=FILM).status_code == 202


def test_a_study_registered_with_channel_numbers_takes_no_film(client):
    sid = register(client).json()["id"]
    r = filmed_run(client, sid, film=FILM)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "STUDY_MISMATCH"
    assert "not a film" in r.json()["detail"]["message"]


def test_a_film_is_part_of_what_the_digest_fixes(client):
    plain = register(client).json()
    filmed = register(client, **FILMED).json()
    assert plain["digest"] != filmed["digest"]


def test_a_run_under_a_filmed_study_says_where_the_film_sits(client):
    # Without a placement the film would be laid at the array's origin, which is a corner: the run would
    # stimulate electrodes nobody chose. The study asks for the placement instead of guessing one.
    sid = register(client, **FILMED).json()["id"]
    r = submit(client, {"study": sid, "template": "stim_response", "device": "sim-01", "culture": "SIM-01"})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "PLACEMENT_REQUIRED"
    assert "where the film sits" in r.json()["detail"]["message"]


def test_a_hole_moved_by_nothing_is_not_a_deviation(client):
    sid = register(client, **FILMED).json()["id"]
    r = filmed_run(client, sid, placement={"x_um": 400, "y_um": 400, "rotation_deg": 0,
                                           "moved": {"s2": {"dx_um": 0, "dy_um": 0}}})
    assert r.status_code == 202


def test_a_film_whose_hole_has_no_position_is_refused_at_registration(client):
    # A study cannot be edited once registered, so a film that cannot be read has to be caught here.
    bad = {"holes": [{"id": "s1", "param": "channels", "role": "stim", "x_um": "left", "y_um": 0}]}
    r = register(client, **{**FILMED, "film": bad})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "SPEC_INVALID"
    assert "position in micrometres" in r.json()["detail"]["message"]


def test_a_film_that_fills_a_parameter_the_template_does_not_have_is_refused(client):
    bad = {"holes": [{"id": "s1", "param": "pressure", "role": "stim", "x_um": 0, "y_um": 0}]}
    r = register(client, **{**FILMED, "film": bad})
    assert r.status_code == 422
    assert "no parameter called pressure" in r.json()["detail"]["message"]


def test_a_study_with_an_unreadable_film_still_compares_rather_than_failing(client):
    # Registered before films were read at registration. Reading two studies as the same thing must not
    # raise, so an old row stays answerable instead of becoming a server error.
    from cellenv_server.services.studies import _holes
    assert _holes({"holes": [{"id": "s1", "param": "channels", "role": "stim", "x_um": "left", "y_um": 0}]}) \
        == _holes({"holes": [{"id": "s1", "param": "channels", "role": "stim", "x_um": "left", "y_um": 0}]})


def test_a_study_shows_the_film_it_registered(client):
    # The console needs it to say what the study fixed; without it a filmed study looks like one with no
    # channels registered at all.
    sid = register(client, **FILMED).json()["id"]
    seen = client.get(f"/api/v1/studies/{sid}").json()
    assert [h["id"] for h in seen["film"]["holes"]] == ["s1", "s2"]
    assert client.get("/api/v1/studies").json()[0]["film"]["holes"][0]["param"] == "channels"


def test_a_placement_that_is_a_list_of_moved_holes_is_a_refusal_not_a_server_error(client):
    # `moved` is read here, before the placement itself is read, so what it is keyed by has to be checked
    # here too: a list where a map belongs was an error with no answer in it.
    sid = register(client, **FILMED).json()["id"]
    r = filmed_run(client, sid, placement={"x_um": 400, "y_um": 400, "rotation_deg": 0, "moved": ["s2"]})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "PLACEMENT_INVALID"


def test_a_run_with_an_empty_placement_is_refused_rather_than_laid_in_the_corner(client):
    # An empty object once passed as a placement and put the film on the array's own origin, a corner.
    sid = register(client, **FILMED).json()["id"]
    r = filmed_run(client, sid, placement={})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "PLACEMENT_REQUIRED"


def test_a_film_that_no_run_could_use_is_refused_at_registration(client):
    # A study cannot be edited, so a film whose holes stimulate a parameter the template listens to, or
    # which puts two holes in one spot, is refused while it is being registered rather than at every run.
    wrong = {"holes": [{"id": "s1", "param": "channels", "role": "observe", "x_um": 0, "y_um": 0}]}
    r = register(client, **{**FILMED, "film": wrong})
    assert r.status_code == 422 and "film:" in str(r.json()["detail"])
    stacked = {"holes": [{"id": "s1", "param": "channels", "role": "stim", "x_um": 0, "y_um": 0},
                         {"id": "s2", "param": "channels", "role": "stim", "x_um": 0, "y_um": 0}]}
    r = register(client, **{**FILMED, "film": stacked})
    assert r.status_code == 422 and "film:" in str(r.json()["detail"])


def test_a_run_under_a_filmed_study_keeps_the_values_the_study_fixed(client):
    # The console locks these fields; the gateway is what makes the lock true.
    sid = register(client, **FILMED).json()["id"]
    r = filmed_run(client, sid, params={**FILMED["params"], "trials": 3})
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "STUDY_MISMATCH"
