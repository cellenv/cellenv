import json
import pathlib
import re

import pytest

from cellenv import Envelope, EnvelopeViolation, JobState, LocalRunner, Pulse, load_backend
from cellenv.envelope import ChargeLedger  # = cellenv_envelope.Guard
from cellenv.templates import Baseline, StimResponse

SRC = pathlib.Path(__file__).resolve().parents[1] / "src" / "cellenv"


def test_core_has_no_vendor_imports():
    for f in SRC.rglob("*.py"):
        assert not re.search(r"^\s*(import|from)\s+cl(\.|\s|$)", f.read_text(), re.M), f


def test_envelope_rejects_out_of_range():
    env = Envelope(max_amplitude_ua=3.0)
    with pytest.raises(EnvelopeViolation):
        env.check_pulse(Pulse(200, 5.0))
    with pytest.raises(EnvelopeViolation):
        env.check_pulse(Pulse(210, 1.0))           # not a 20 us step
    with pytest.raises(EnvelopeViolation):
        env.check_channels([64])


def test_ledger_rate_and_budget():
    led = ChargeLedger(Envelope(max_pulses_per_channel_per_s=10, max_charge_per_run_nc=1.0))
    led.admit(0.0, [1], Pulse(200, 1.0))           # 0.4 nC
    with pytest.raises(EnvelopeViolation):
        led.admit(0.05, [1], Pulse(200, 1.0))      # faster than 10 Hz
    led.admit(0.2, [1], Pulse(200, 1.0))           # 0.8 nC total
    with pytest.raises(EnvelopeViolation):
        led.admit(0.4, [1], Pulse(200, 1.0))       # would exceed 1.0 nC


def test_schema_error_is_rejected_before_queue(tmp_path):
    r = LocalRunner(load_backend("sim"), str(tmp_path))
    job = r.submit(StimResponse, channels=[1], amplitude_ua=9.0)
    assert job.state is JobState.REJECTED and job.error.startswith("SPEC_INVALID")
    assert r.queue == []


def test_stim_response_end_to_end(tmp_path):
    r = LocalRunner(load_backend("sim"), str(tmp_path), device_options={"seed": 7})
    r.submit(StimResponse, channels=[27, 28], trials=30, iti_s=0.5, baseline_s=5, record=True)
    r.submit(Baseline, duration_s=15)
    stim_job, base_job = r.run_all()
    assert stim_job.state is JobState.COMPLETED, stim_job.error
    out = pathlib.Path(stim_job.output_dir)
    man = json.loads((out / "manifest.json").read_text())
    assert man["format"] == "cellenv-result/1" and man["simulated"] is True
    assert {f["name"] for f in man["files"]} >= {"cellenv_result.json", "stim_ledger.jsonl", "recording.npz"}
    assert len((out / "stim_ledger.jsonl").read_text().splitlines()) == 30
    # evoked activity should exceed spontaneous activity in the same 100 ms window
    s = stim_job.summary
    # on the stimulated channels, spikes in the 100 ms window after a pulse exceed spontaneous counts
    evoked = sum(s["mean_per_channel"][c] for c in (27, 28))
    spont = sum(base_job.summary["per_channel_hz"][c] * 0.1 for c in (27, 28))
    assert evoked > 3 * spont
    assert set(s["top_channels"][:2]) <= {19, 20, 26, 27, 28, 29, 35, 36}


def test_same_seed_same_result(tmp_path):
    def once(d):
        r = LocalRunner(load_backend("sim"), str(d), device_options={"seed": 3})
        r.submit(StimResponse, channels=[10], trials=5, baseline_s=1)
        return r.run_all()[0].summary
    assert once(tmp_path / "a") == once(tmp_path / "b")


def test_site_policy_rejects_at_submit(tmp_path):
    from cellenv.templates.stim_response import StimResponse
    lab = Envelope(id="lab", max_amplitude_ua=1.0)
    r = LocalRunner(load_backend("sim"), str(tmp_path), policy=lab)
    job = r.submit(StimResponse, channels=[27], amplitude_ua=1.5, trials=3, baseline_s=0)
    assert job.state == JobState.REJECTED and job.error.startswith("SAFETY_ENVELOPE: AMPLITUDE")
    assert r.queue == []


def test_culture_budget_across_jobs_and_audit_in_result(tmp_path):
    import json as _json

    from cellenv.envelope import CultureStore, verify_chain
    from cellenv.templates.stim_response import StimResponse
    store = CultureStore(str(tmp_path / "cultures.jsonl"))
    lab = Envelope(id="lab", max_charge_per_culture_day_nc=13.0)   # 1 ch x 0.6 nC x 20 trials = 12 nC per job
    r = LocalRunner(load_backend("sim"), str(tmp_path), policy=lab, culture_id="c-7", store=store,
                    device_options={"seed": 3})
    p = dict(channels=[27], width_us=200, amplitude_ua=1.5, trials=20, iti_s=0.2, baseline_s=0)
    first = r.submit(StimResponse, **p); r.run_all()
    assert first.state == JobState.COMPLETED
    out = tmp_path / next(d for d in tmp_path.iterdir() if d.is_dir()).name
    man = _json.loads((out / "manifest.json").read_text())
    audit = [_json.loads(l) for l in (out / "audit.jsonl").read_text().splitlines()]
    assert verify_chain(audit) is None and man["safety"]["audit_head"] == audit[-1]["hash"]
    second = r.submit(StimResponse, **p)            # same culture, same day: budget already used
    assert second.state == JobState.REJECTED and "CULTURE_BUDGET" in second.error


def _probe(body, backend=None, tmp_path=None):
    """Run a one-off template whose run() is `body`; return the job, manifest and audit entries."""
    from cellenv.template import Template, TemplateConfig

    class Probe(Template):
        id = "probe"
        Config = TemplateConfig

        def run(self, ctx):
            return body(ctx) or {}
    r = LocalRunner(backend or load_backend("sim"), str(tmp_path))
    job = r.run_one(r.submit(Probe, baseline_s=0))
    out = pathlib.Path(job.output_dir)
    return (job, json.loads((out / "manifest.json").read_text()),
            [json.loads(l) for l in (out / "audit.jsonl").read_text().splitlines()])


def test_stimulating_through_ctx_device_is_guarded(tmp_path):
    job, man, audit = _probe(lambda ctx: ctx.device.stim([1], Pulse(400, 50.0)), tmp_path=tmp_path / "over")
    assert job.state is JobState.FAILED and job.error.startswith("SAFETY_ENVELOPE")
    assert man["safety"]["denied"] == 1 and audit[-1]["kind"] == "deny"
    job, man, audit = _probe(lambda ctx: ctx.device.stim([1], Pulse(200, 1.0)) and None, tmp_path=tmp_path / "ok")
    assert job.state is JobState.COMPLETED and man["total_charge_nc"] == 0.4 and audit[-1]["kind"] == "stim_delivered"


def test_ctx_device_keeps_the_interface_and_nothing_else(tmp_path):
    from cellenv import Device

    def body(ctx):
        d = ctx.device
        assert isinstance(d, Device) and d.is_simulated and d.channel_count == 64
        assert d.observe(0.1).end_s == d.now() and d.info()["backend"] == "sim"
        assert not hasattr(d, "rng")               # the backend's own attributes are not passed on
        with pytest.raises(RuntimeError):
            d.close()
    job, _, _ = _probe(body, tmp_path=tmp_path)
    assert job.state is JobState.COMPLETED, job.error


def test_device_failure_is_recorded_and_its_charge_stays_counted(tmp_path):
    from cellenv.backends.sim import SimBackend, SimDevice

    class Failing(SimDevice):
        def stim(self, channels, pulse):
            raise OSError("amplifier not responding")

    class Backend(SimBackend):
        def open(self, **options):
            return Failing()
    job, man, audit = _probe(lambda ctx: ctx.stim([1], Pulse(200, 1.0)), Backend(), tmp_path)
    assert job.state is JobState.FAILED and "amplifier" in job.error
    assert [e["kind"] for e in audit] == ["open", "stim", "stim_failed"]
    assert audit[2]["stim_seq"] == audit[1]["seq"] and "amplifier" in audit[2]["error"]
    assert man["safety"]["failed"] == 1 and man["total_charge_nc"] == 0.4


def test_show_reports_an_audit_log_cut_short(tmp_path, capsys):
    from cellenv.cli import main
    r = LocalRunner(load_backend("sim"), str(tmp_path))
    r.submit(StimResponse, channels=[1], trials=3, baseline_s=0)
    job = r.run_all()[0]
    assert main(["show", job.id, "--out", str(tmp_path)]) == 0
    log = pathlib.Path(job.output_dir) / "audit.jsonl"
    log.write_text("".join(log.read_text().splitlines(keepends=True)[:-1]))
    assert main(["show", job.id, "--out", str(tmp_path)]) != 0
    assert "BROKEN" in capsys.readouterr().out


def test_top_channels_break_ties_towards_the_lower_channel(tmp_path):
    # An unstable sort orders equal means by processor, so one seed gave two summaries on two machines.
    for seed in range(6):
        r = LocalRunner(load_backend("sim"), tmp_path, device_options={"seed": seed})
        r.submit(StimResponse, channels=[27], trials=5, iti_s=0.2, baseline_s=0)
        s = r.run_all()[0].summary
        mean = s["mean_per_channel"]
        assert s["top_channels"] == sorted(range(64), key=lambda c: (-mean[c], c))[:5]
