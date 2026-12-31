import json
from pathlib import Path

import pytest

from cellenv import Cancelled, Envelope, JobState, LocalRunner, Pulse, RunContext, Template, TemplateConfig, load_backend
from cellenv.envelope import Guard
from cellenv.template import firing_stats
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


# ---------------- how long a stop may take ----------------
class LongLook(Template[TemplateConfig]):
    """Records in one call for as long as it is told: what a stop has to interrupt."""
    id, title = "long_look", "One long recording"
    Config, stimulates = TemplateConfig, False

    def run(self, ctx):
        return firing_stats(ctx.observe(60.0))


def counting_device(seconds: list[float]):
    """The simulator, with every observation's length written down as it is asked for."""
    device = load_backend("sim").open(seed=3)
    observe = device.observe

    def watched(duration_s):
        seconds.append(duration_s)
        return observe(duration_s)
    device.observe = watched
    return device


def test_a_long_recording_is_taken_in_slices_so_a_stop_is_seen_within_the_bound():
    asked: list[float] = []
    device = counting_device(asked)
    guard = Guard(Envelope(), "cul", 1.0)
    ctx = RunContext(device, TemplateConfig(), guard, None, lambda: len(asked) >= 3, max_stop_s=0.5)
    with pytest.raises(Cancelled):
        ctx.observe(60.0)
    assert asked == [0.5, 0.5, 0.5]            # it stopped after the third slice, not after 60 s


def test_what_a_sliced_recording_returns_is_the_window_one_call_would_give():
    whole = RunContext(counting_device([]), TemplateConfig(), Guard(Envelope(), "cul", 1.0), max_stop_s=60).observe(6.0)
    sliced = RunContext(counting_device([]), TemplateConfig(), Guard(Envelope(), "cul", 1.0), max_stop_s=0.5).observe(6.0)
    assert (whole.start_s, whole.end_s) == (sliced.start_s, sliced.end_s)
    assert int(whole.counts.sum()) == int(sliced.counts.sum()) and len(whole.events) == len(sliced.events)
    assert firing_stats(whole) == firing_stats(sliced)       # same seed, same device, same numbers


def test_a_short_recording_is_one_call_as_before():
    asked: list[float] = []
    RunContext(counting_device(asked), TemplateConfig(), Guard(Envelope(), "cul", 1.0), max_stop_s=2.0).observe(1.5)
    assert asked == [1.5]


def test_a_stop_during_a_run_is_seen_within_the_bound(tmp_path):
    r = LocalRunner(load_backend("sim"), out_root=str(tmp_path), device_options={"seed": 3}, max_stop_s=0.5)
    job = r.submit(LongLook, baseline_s=0)
    r.run_one(job, should_stop=lambda: True)
    assert job.state == JobState.CANCELLED


def test_a_stop_while_the_run_is_being_measured_afterwards_keeps_what_was_measured(tmp_path):
    """The experiment is over by then, so the recording is cut short rather than thrown away."""
    r = LocalRunner(load_backend("sim"), out_root=str(tmp_path), device_options={"seed": 3}, max_stop_s=0.5)
    # the gap between trials is the window itself, so the last pulse is the end of the experiment
    job = r.submit(REGISTRY["stim_response"], channels=[27], trials=1, iti_s=0.2, window_ms=200, baseline_s=20.0)
    done_stimulating = []
    r.run_one(job, on_event=lambda e: done_stimulating.append(e) if e["kind"] == "trial" else None,
              should_stop=lambda: bool(done_stimulating))
    assert job.state == JobState.COMPLETED                   # the stop came after the last pulse
    post = json.loads((Path(job.output_dir) / "baseline_post.json").read_text())
    pre = json.loads((Path(job.output_dir) / "baseline_pre.json").read_text())
    assert pre["duration_s"] == 20.0                         # the run itself measured the full 20 s before
    assert 0 < post["duration_s"] <= 1.0                     # and was cut short afterwards, keeping what it had


def test_a_bound_of_zero_or_less_is_refused(tmp_path):
    for bad in (0, -1.0):
        with pytest.raises(ValueError, match="max_stop_s"):
            LocalRunner(load_backend("sim"), out_root=str(tmp_path), max_stop_s=bad)
        with pytest.raises(ValueError, match="max_stop_s"):
            RunContext(counting_device([]), TemplateConfig(), Guard(Envelope(), "cul", 1.0), max_stop_s=bad)


# ---------------- every window is reported as it happens ----------------
def _seen(**kw):
    """A context that keeps the events it emitted, and the list they went to as they happened."""
    out: list[dict] = []
    ctx = RunContext(counting_device([]), TemplateConfig(), Guard(Envelope(), "cul", 1.0),
                     on_event=out.append, max_stop_s=60, **kw)
    return ctx, out


def test_a_window_is_reported_with_the_spikes_each_electrode_saw():
    ctx, out = _seen()
    window = ctx.observe(0.2)
    events = [e for e in out if e["kind"] == "window"]
    assert len(events) == 1
    ev = events[0]
    assert ev["n"] == 1 and ev["start_s"] == round(window.start_s, 6) and ev["end_s"] == round(window.end_s, 6)
    assert ev["counts"] == [int(c) for c in window.counts]
    assert ev["spikes"] == sum(ev["counts"])
    assert ev["stimulated"] is False
    assert ev["round_trip_ms"] >= 0            # what the call cost beyond the recording, never negative


def test_the_windows_are_numbered_in_the_order_they_were_taken():
    ctx, out = _seen()
    for _ in range(3):
        ctx.observe(0.05)
    assert [e["n"] for e in out if e["kind"] == "window"] == [1, 2, 3]


def test_a_window_says_whether_a_pulse_was_delivered_in_it():
    ctx, out = _seen()
    ctx.observe(0.05)
    ctx.stim([0], Pulse(width_us=200, amplitude_ua=1.0))
    ctx.observe(0.05)
    ctx.observe(0.05)
    assert [e["stimulated"] for e in out if e["kind"] == "window"] == [False, True, False]


def test_a_sliced_recording_is_still_one_window():
    """A stop is seen every max_stop_s, which is how the recording is taken, not what it is."""
    out: list[dict] = []
    ctx = RunContext(counting_device([]), TemplateConfig(), Guard(Envelope(), "cul", 1.0),
                     on_event=out.append, max_stop_s=0.1)
    ctx.observe(0.5)
    assert len([e for e in out if e["kind"] == "window"]) == 1


def test_a_check_reports_no_windows_because_its_observations_are_a_measurement():
    ctx, out = _seen(windows=False)
    ctx.observe(0.001)
    assert [e for e in out if e["kind"] == "window"] == []
