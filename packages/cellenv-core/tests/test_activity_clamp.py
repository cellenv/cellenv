import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from cellenv import Envelope, JobState, LocalRunner, load_backend
from cellenv.templates import REGISTRY

TPL = REGISTRY["activity_clamp"]
BASE = {"channels": [27], "sense_channels": [26, 28, 19, 35], "duration_s": 5, "baseline_s": 0}


def run(tmp_path, policy=None, **params):
    r = LocalRunner(load_backend("sim"), out_root=str(tmp_path), device_options={"seed": 3}, policy=policy)
    job = r.submit(TPL, **{**BASE, **params})
    if job.state == JobState.QUEUED:
        r.run_one(job)
    return job


def test_stimulates_only_when_below_target(tmp_path):
    job = run(tmp_path, target_spikes=4)
    assert job.state == JobState.COMPLETED
    s = job.summary
    assert s["windows"] == 50 and 0 < s["pulses"] <= 49
    assert s["mean_spikes_with_pulse"] > s["mean_spikes_without_pulse"]     # the loop drives activity up
    ledger = (Path(job.output_dir) / "stim_ledger.jsonl").read_text().splitlines()
    assert len(ledger) == s["pulses"]


def test_unreachable_target_stops_at_max_pulses(tmp_path):
    job = run(tmp_path, target_spikes=500, max_pulses=7)
    assert job.state == JobState.COMPLETED
    assert job.summary["pulses"] == 7 and job.summary["max_pulses_reached"]


def test_low_target_needs_no_stimulation(tmp_path):
    job = run(tmp_path, target_spikes=1, sense_channels=list(range(64))[:16])
    assert job.summary["pulses"] < job.summary["windows"] // 2


def test_preflight_checks_the_worst_case(tmp_path):
    # 49 possible pulses x 0.2 nC: rejected before anything runs when the lab allows less, even if the loop
    # would have fired rarely
    lab = Envelope(id="lab", max_charge_per_run_nc=5.0)
    job = run(tmp_path, policy=lab, target_spikes=1)
    assert job.state == JobState.REJECTED and "RUN_BUDGET" in job.error
    assert job.output_dir is None or not any(Path(job.output_dir).glob("stim_ledger.jsonl"))


def test_plan_is_bounded_by_max_pulses_and_rate():
    cfg = TPL.Config(**{**BASE, "max_pulses": 3})
    plan = TPL().plan(cfg)
    assert len(plan) == 3 and [round(p[0], 3) for p in plan] == [0.1, 0.2, 0.3]


def test_config_rejects_a_single_window():
    with pytest.raises(ValidationError):
        TPL.Config(**{**BASE, "duration_s": 1, "window_ms": 1000})
    assert json.dumps(TPL.info())
