"""The lab audit chain: replacing its key, and a witness outside the data folder."""
import hashlib
import json
import shutil
import sqlite3
import time

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from test_api import SR, settings, submit, wait

from cellenv_envelope import key_id
from cellenv_server import cli
from cellenv_server.db import Database
from cellenv_server.main import create_app
from cellenv_server.services.audit import AuditKeyError, LabAudit, _canon
from cellenv_server.services.lab import Lab


def verify(tmp_path, **kw):
    s = settings(tmp_path, **kw)
    lab = Lab(s)
    try:
        return lab.audit.verify()
    finally:
        lab.close()


def edit(tmp_path, sql, *args):
    db = sqlite3.connect(tmp_path / "data" / "cellenv.db")
    with db:
        db.execute(sql, args)
    db.close()


# ---------------- keys ----------------
def test_a_replaced_key_keeps_the_whole_chain_verifiable(tmp_path):
    s = settings(tmp_path, audit_key="old")
    with TestClient(create_app(s)) as c:
        done = wait(c, submit(c, SR).json()["id"])
    with TestClient(create_app(settings(tmp_path, audit_key="new", audit_verify_keys=["old"]))) as c:
        v = c.get("/api/v1/audit/verify").json()
        assert v["ok"] and v["signed"] and v["signed_from"] == 0
        assert c.get(f"/api/v1/audit/jobs/{done['id']}/verify").json()["ok"]            # the run was signed with it too
        assert c.get(f"/api/v1/jobs/{done['id']}/share").json()["problems"] == []
        change = c.get("/api/v1/audit", params={"stage": "audit"}).json()["items"][0]
        assert change["code"] == "KEY_CHANGED" and key_id(b"old") in change["message"] and key_id(b"new") in change["message"]
        assert wait(c, submit(c, SR).json()["id"])["state"] == "COMPLETED"
    v = verify(tmp_path, audit_key="new")                                                # the old one was forgotten
    assert not v["ok"] and v["broken_at"] == 0 and v["unknown_key"] == key_id(b"old")
    assert verify(tmp_path, audit_key="new", audit_verify_keys=["old"])["ok"]            # and nothing was lost by it


def test_signing_can_start_on_a_lab_that_has_been_running(tmp_path):
    n = verify(tmp_path)["entries"]
    v = verify(tmp_path, audit_key="k")
    assert v["ok"] and v["signed_from"] == n
    edit(tmp_path, "UPDATE audit SET message='edited' WHERE seq=0")                       # what came before is still chained
    assert verify(tmp_path, audit_key="k")["broken_at"] == 0


def test_a_signed_lab_does_not_go_on_unsigned(tmp_path, monkeypatch, capsys):
    before = verify(tmp_path, audit_key="k")["entries"]
    with pytest.raises(AuditKeyError, match="CELLENV_AUDIT_KEY"):
        Lab(settings(tmp_path))
    monkeypatch.setattr(cli, "get_settings", lambda: settings(tmp_path))
    with pytest.raises(SystemExit, match="CELLENV_AUDIT_KEY"):                           # nor from a command beside it
        cli.main(["user", "add", "Ana", "--role", "researcher"])
    assert verify(tmp_path, audit_key="k")["entries"] == before


def test_a_replaced_key_cannot_write_the_end_of_the_chain(tmp_path):
    verify(tmp_path, audit_key="old")
    n = verify(tmp_path, audit_key="new", audit_verify_keys=["old"])["entries"]
    db = Database(tmp_path / "data" / "cellenv.db")
    db.execute("DELETE FROM audit WHERE seq=?", (n - 1,))
    LabAudit(db, b"old").append("health", "record", "written with a key that leaked")
    v = LabAudit(db, b"new", [b"new", b"old"]).verify()
    db.close()
    assert not v["ok"] and v["broken_at"] == n - 1


def test_a_chain_signed_by_0_2_0_verifies_and_goes_on(tmp_path):
    from cellenv_envelope.audit import sign
    verify(tmp_path)
    db, prev = Database(tmp_path / "data" / "cellenv.db"), "0" * 64
    for e in db.all("SELECT * FROM audit ORDER BY seq"):                                  # signed, and no key_id
        body = {k: v for k, v in e.items() if k not in ("hash", "sig", "key_id")} | {"prev": prev}
        prev = hashlib.sha256(_canon(body)).hexdigest()
        db.execute("UPDATE audit SET prev=?, hash=?, sig=? WHERE seq=?", (body["prev"], prev, sign(b"k", prev), e["seq"]))
    n = db.one("SELECT COUNT(*) AS n FROM audit")["n"]
    db.close()
    v = verify(tmp_path, audit_key="k")
    assert v["ok"] and v["signed_from"] == 0 and v["entries"] == n                        # the same key: no change to note
    assert verify(tmp_path, audit_key="new", audit_verify_keys=["k"])["ok"]


# ---------------- a run and the lab's record of it ----------------
def test_a_run_rewritten_together_with_its_manifest_is_caught(client_job):
    c, s, job = client_job
    out = s.runs_dir / f"stim_response-{job['id']}"
    log, prev = [json.loads(x) for x in (out / "audit.jsonl").read_text().splitlines()], "0" * 64
    for e in log:
        if e["kind"] == "stim":
            e["amplitude_ua"] = 0.1
        e["prev"] = prev
        prev = e["hash"] = hashlib.sha256(_canon({k: v for k, v in e.items() if k != "hash"})).hexdigest()
    (out / "audit.jsonl").write_text("".join(json.dumps(e) + "\n" for e in log))
    m = json.loads((out / "manifest.json").read_text())
    m["safety"]["audit_head"] = prev
    for f in m["files"]:
        f["sha256"] = hashlib.sha256((out / f["name"]).read_bytes()).hexdigest()
    (out / "manifest.json").write_text(json.dumps(m))
    db = Database(s.db_path)
    db.update("jobs", "id", job["id"], manifest=m)
    db.close()
    v = c.get(f"/api/v1/audit/jobs/{job['id']}/verify").json()
    assert not v["ok"] and v["broken_at"] == len(log)
    assert c.get(f"/api/v1/jobs/{job['id']}/crate").status_code == 409


@pytest.fixture
def client_job(tmp_path):
    s = settings(tmp_path)
    with TestClient(create_app(s)) as c:
        yield c, s, wait(c, submit(c, SR).json()["id"])


# ---------------- the witness ----------------
def test_entries_cut_from_the_end_are_caught_by_the_witness(tmp_path):
    w = tmp_path / "elsewhere.jsonl"
    v = verify(tmp_path, audit_witness=w)
    n = v["entries"]
    assert v["ok"] and json.loads(w.read_text().splitlines()[-1])["seq"] == n - 1
    edit(tmp_path, "DELETE FROM audit WHERE seq>=?", n - 1)
    assert verify(tmp_path)["ok"]                                                         # the chain alone cannot tell
    v = verify(tmp_path, audit_witness=w)
    assert not v["ok"] and v["broken_at"] == n - 1 and v["witness"]["differs_at"] == n - 1
    lab = Lab(settings(tmp_path, audit_witness=w))
    for _ in range(5):
        lab.audit.append("health", "record", "life goes on")
    lab.close()
    assert verify(tmp_path, audit_witness=w)["broken_at"] == n - 1                        # new entries do not cover it up


def test_a_key_and_a_witness_can_be_set_in_the_same_restart(tmp_path, caplog):
    verify(tmp_path)
    v = verify(tmp_path, audit_key="k", audit_witness=tmp_path / "w.jsonl")
    assert v["ok"] and v["witness"]["ok"] and v["witness"]["last_seq"] == v["entries"] - 1
    assert "witness cannot be" not in caplog.text


def test_a_data_folder_put_back_to_an_earlier_copy_is_caught(tmp_path):
    w = tmp_path / "elsewhere.jsonl"
    verify(tmp_path, audit_witness=w)
    shutil.copytree(tmp_path / "data", tmp_path / "copy")
    lab = Lab(settings(tmp_path, audit_witness=w))
    lab.audit.append("health", "deny", "the entry somebody would rather not have")
    lab.close()
    shutil.rmtree(tmp_path / "data")
    (tmp_path / "copy").rename(tmp_path / "data")
    assert not verify(tmp_path, audit_witness=w)["ok"]


def test_a_witness_that_cannot_be_written_does_not_stop_the_lab_and_catches_up(tmp_path, monkeypatch):
    monkeypatch.setattr("cellenv_server.services.witness.RETRY_S", 0.05)
    w = tmp_path / "share" / "witness.jsonl"
    w.parent.mkdir()
    lab = Lab(settings(tmp_path, audit_witness=w))
    lab.audit.witness.flush()
    w.parent.rename(tmp_path / "unmounted")
    w.parent.mkdir()
    lab.audit.append("health", "record", "while the share is away")
    lab.audit.witness.flush()
    v = lab.audit.verify()
    assert v["ok"] and not v["witness"]["ok"] and v["witness"]["error"]
    assert not w.exists()                                                                 # no new file under the mount point
    w.parent.rmdir()
    (tmp_path / "unmounted").rename(w.parent)
    end = time.time() + 5
    while not lab.audit.verify()["witness"]["ok"] and time.time() < end:
        time.sleep(0.02)
    v = lab.audit.verify()
    assert v["witness"]["ok"] and v["witness"]["last_seq"] == v["entries"] - 1
    lab.close()


def test_the_witness_must_be_outside_the_data_folder(tmp_path):
    with pytest.raises(ValidationError, match="outside"):
        settings(tmp_path, audit_witness=tmp_path / "data" / "witness.jsonl")


def test_audit_verify_command(tmp_path, monkeypatch, capsys):
    kw = {"audit_key": "k", "audit_witness": tmp_path / "w.jsonl"}
    n = verify(tmp_path, **kw)["entries"]
    monkeypatch.setattr(cli, "get_settings", lambda: settings(tmp_path, **kw))
    with pytest.raises(SystemExit) as e:
        cli.main(["audit", "verify"])
    out = capsys.readouterr().out
    assert e.value.code == 0 and "chain intact" in out and "agrees" in out
    edit(tmp_path, "DELETE FROM audit WHERE seq=?", n - 1)
    with pytest.raises(SystemExit) as e:
        cli.main(["audit", "verify"])
    assert e.value.code == 1 and f"broken at seq {n - 1}" in capsys.readouterr().out


def test_a_command_beside_a_running_server_leaves_its_runs_alone(tmp_path, monkeypatch, capsys):
    s = settings(tmp_path)
    monkeypatch.setattr(cli, "get_settings", lambda: s)
    with TestClient(create_app(s)) as c:
        job = submit(c, {"template": "stim_response", "params": {"channels": [27], "trials": 400, "baseline_s": 60}}).json()
        db = Database(s.db_path)
        db.update("jobs", "id", job["id"], state="RUNNING")
        cli.main(["user", "add", "Ana", "--role", "researcher"])
        assert db.one("SELECT code FROM jobs WHERE id=?", (job["id"],))["code"] != "INTERRUPTED"
        db.close()
