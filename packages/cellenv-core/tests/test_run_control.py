import json
from pathlib import Path

from cellenv import JobState, LocalRunner, load_backend
from cellenv.templates import REGISTRY


def runner(tmp_path):
    return LocalRunner(load_backend("sim"), out_root=str(tmp_path), device_options={"seed": 3})


def test_progress_events_stream_live(tmp_path):
    r = runner(tmp_path)
    job = r.submit(REGISTRY["stim_response"], channels=[27], trials=4, baseline_s=0)
    seen = []
    r.run_one(job, on_event=seen.append)
    assert job.state == JobState.COMPLETED
    prog = [e for e in seen if e["kind"] == "progress"]
    assert [p["done"] for p in prog] == [1, 2, 3, 4] and prog[-1]["total"] == 4


def test_cancel_stops_at_next_boundary_and_keeps_records(tmp_path):
    r = runner(tmp_path)
    job = r.submit(REGISTRY["stim_response"], channels=[27], trials=50, baseline_s=0)
    seen = []
    r.run_one(job, on_event=seen.append, should_stop=lambda: len(seen) >= 6)
    assert job.state == JobState.CANCELLED
    out = Path(job.output_dir)
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["state"] == "CANCELLED"
    assert 0 < len((out / "stim_ledger.jsonl").read_text().splitlines()) < 50


def test_reservoir_features_matrix_and_plan(tmp_path):
    tpl = REGISTRY["reservoir_features"]
    params = dict(inputs=[[1, 0, 1], [0, 1, 0], [0.4, 0.9, 0.2]], input_channels=[18, 27, 36], baseline_s=0)
    r = runner(tmp_path)
    job = r.submit(tpl, **params)
    assert job.state == JobState.QUEUED
    r.run_one(job)
    assert job.state == JobState.COMPLETED
    assert job.summary["inputs"] == 3 and job.summary["feature_shape"] == [64, 3]
    assert len(tpl().plan(tpl.Config(**params))) == 3     # spatial: one stim per input with any channel on


def test_reservoir_rejects_wrong_vector_length(tmp_path):
    job = runner(tmp_path).submit(REGISTRY["reservoir_features"], inputs=[[1, 0]], input_channels=[1, 2, 3])
    assert job.state == JobState.REJECTED and job.error.startswith("SPEC_INVALID")


def test_catalog_info():
    info = REGISTRY["stim_response"].info()
    assert (info["title"] and info["estimated_duration_s"] is None) or info["estimated_duration_s"] >= 0
    assert REGISTRY["baseline"].info()["stimulates"] is False
