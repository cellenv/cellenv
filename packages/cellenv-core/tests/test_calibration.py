"""What a device says about itself, what is measured on it, and what the lab declared."""
from __future__ import annotations

import itertools
import json

import pytest

from cellenv import calibration, cli
from cellenv.backends.sim import SimDevice
from cellenv.device import DeviceSpec, Electrode, grid_electrodes, spec_of
from cellenv.envelope import Envelope, Pulse, verify_chain
from cellenv.layout import Layout


def test_a_grid_is_numbered_row_by_row_and_knows_its_pitch():
    spec = DeviceSpec(backend="x", model="y", channel_count=4, is_simulated=False,
                      electrodes=grid_electrodes(2, 2, 200.0), calls=["stim"])
    assert [(e.channel, e.x_um, e.y_um) for e in spec.electrodes] == [
        (0, 0.0, 0.0), (1, 200.0, 0.0), (2, 0.0, 200.0), (3, 200.0, 200.0)]
    assert spec.pitch_um == 200.0


def test_an_array_with_its_corners_left_out_keeps_the_other_channel_numbers():
    electrodes = grid_electrodes(3, 3, 100.0, skip=(0, 2, 6, 8))
    assert [e.channel for e in electrodes] == [1, 3, 4, 5, 7]


def test_a_spec_survives_a_round_trip_through_json():
    spec = SimDevice().spec()
    again = DeviceSpec.from_dict(json.loads(json.dumps(spec.as_dict())))
    assert again.as_dict() == spec.as_dict()


def test_an_adapter_without_a_spec_still_answers_what_can_be_seen_from_outside():
    class Old:
        channel_count, is_simulated = 32, False

        def stim(self, channels, pulse): return 0.0
        def observe(self, duration_s): raise NotImplementedError
        def start_recording(self, path): pass
        def close(self): pass
        def info(self): return {"backend": "old", "model": "m/1"}

    spec = spec_of(Old())
    assert (spec.backend, spec.channel_count, spec.electrodes) == ("old", 32, [])
    assert "stim" in spec.calls and "record" in spec.calls
    assert spec.round_trip_ms is None and spec.settle_ms is None
    assert any("no spec" in n for n in spec.notes)


def test_the_round_trip_is_the_whole_call_and_is_steady_after_the_first_one():
    dev = SimDevice()
    median, spread, notes = calibration.round_trip(calibration.probe_for(dev), repeats=8)
    assert notes == []
    assert 0 < median < 50          # a simulator on any machine this runs on
    assert spread < 10 * median + 5   # the untimed warm-up call keeps the first one out of the spread


def test_a_device_that_refuses_a_pulse_is_reported_and_not_raised():
    class Refuses(SimDevice):
        def stim(self, channels, pulse):
            raise RuntimeError("stimulation is disabled on this device")

    median, spread, notes = calibration.round_trip(calibration.probe_for(Refuses()), repeats=2)
    assert (median, spread) == (None, None)
    assert "stimulation is disabled" in notes[0]
    settle_ms, notes = calibration.settle(calibration.probe_for(Refuses()), repeats=2)
    assert settle_ms is None and "stimulation is disabled" in notes[0]


@pytest.mark.parametrize("seed", [0, 3, 7, 11, 21])
def test_settling_on_the_simulator_is_no_longer_than_the_decay_its_model_declares(seed):
    """The measurement is a lower bound (see settle's docstring), so it may come in short of the model's
    three time constants, but a device that settled slower than it declares is what must not pass."""
    dev = SimDevice(seed=seed)
    declared = dev.spec().settle_ms                     # three time constants of the evoked decay
    measured, notes = calibration.settle(calibration.probe_for(dev))
    assert measured is not None, notes
    assert 10.0 <= measured <= declared + 15.0, f"{measured} ms measured against {declared} ms declared"
    assert calibration.compare(dev.spec(), _declared(round_trip_ms=None),
                               calibration.Measured(settle_ms=measured, attempted=["settle"])) == []


def test_a_pulse_that_evokes_nothing_is_said_so_rather_than_answered_with_a_number():
    dev = SimDevice(seed=1)
    faint = Pulse(width_us=200, amplitude_ua=0.001)      # inside the envelope, far too small to evoke anything
    measured, notes = calibration.settle(calibration.probe_for(dev), pulse=faint, repeats=10)
    assert measured is None
    assert any("nothing was visible" in n or "no pulse was visible" in n for n in notes)


def test_a_late_noisy_bin_does_not_count_as_the_device_still_settling(monkeypatch):
    """The run of bins after the pulse is the response; a blip half a second later is not."""
    dev = SimDevice(seed=5)
    real = dev.observe
    baseline_bins = int(2.0 / 0.01)
    seen = {"n": 0}

    def observe(duration_s):
        w = real(duration_s)
        seen["n"] += 1
        after = seen["n"] - baseline_bins
        if after > 0 and after % 50 == 45:   # one loud bin, late in every window, baseline left alone
            w.counts[0] += 20
        return w

    monkeypatch.setattr(dev, "observe", observe)
    measured, notes = calibration.settle(calibration.probe_for(dev))
    assert measured is not None and measured < 200.0, notes


def _declared(**over) -> DeviceSpec:
    spec = SimDevice().spec()
    spec.round_trip_ms = 1.0
    return DeviceSpec.from_dict({**spec.as_dict(), **over})


def test_a_device_that_is_what_the_lab_declared_shows_no_differences():
    dev = SimDevice()
    assert calibration.compare(dev.spec(), _declared(round_trip_ms=None)) == []


def test_a_channel_map_off_by_one_row_is_named_channel_by_channel():
    found = SimDevice().spec()
    moved = found.as_dict()
    for e in moved["electrodes"]:
        e["y_um"] = e["y_um"] + 200.0
    diffs = calibration.compare(found, DeviceSpec.from_dict({**moved, "round_trip_ms": None}))
    assert [d.field for d in diffs] == ["electrodes.moved"]
    assert "64 channel(s) sit more than 1 um" in diffs[0].message


def test_a_missing_channel_an_extra_one_and_a_call_the_adapter_does_not_offer():
    found = DeviceSpec(backend="sim", model="m/1", channel_count=2, is_simulated=True,
                       electrodes=[Electrode(0, 0.0, 0.0), Electrode(9, 100.0, 0.0)], calls=["stim", "observe"])
    declared = DeviceSpec(backend="sim", model="m/1", channel_count=2, is_simulated=True,
                          electrodes=[Electrode(0, 0.0, 0.0), Electrode(1, 100.0, 0.0)],
                          calls=["stim", "observe", "record"])
    fields = [d.field for d in calibration.compare(found, declared)]
    assert fields == ["electrodes.missing", "electrodes.extra", "calls"]


def test_a_declared_layout_against_an_adapter_that_reports_none_says_it_cannot_be_checked():
    declared = SimDevice().spec()
    found = DeviceSpec(backend=declared.backend, model=declared.model, channel_count=declared.channel_count,
                       is_simulated=True, electrodes=[], calls=list(declared.calls))
    declared.settle_ms = None
    diffs = calibration.compare(found, declared)
    assert [d.field for d in diffs] == ["electrodes"]
    assert "cannot be checked" in diffs[0].message


def test_a_measured_time_decides_the_comparison_over_what_the_adapter_claims():
    found = SimDevice().spec()          # the adapter claims 60 ms
    measured = calibration.Measured(round_trip_ms=1.0, settle_ms=240.0, repeats=5, attempted=["round_trip", "settle"])
    diffs = calibration.compare(found, _declared(settle_ms=60.0), measured)
    assert [d.field for d in diffs] == ["settle_ms"]
    assert "still visible 240 ms afterwards" in diffs[0].message


def test_a_device_that_settles_faster_than_declared_is_not_held_against_it():
    found = SimDevice().spec()
    measured = calibration.Measured(round_trip_ms=1.0, settle_ms=20.0, repeats=5, attempted=["round_trip", "settle"])
    assert calibration.compare(found, _declared(settle_ms=60.0), measured) == []


def test_a_time_within_a_quarter_of_the_declared_one_agrees_with_it():
    found = SimDevice().spec()
    measured = calibration.Measured(round_trip_ms=1.2, settle_ms=70.0, repeats=5, attempted=["round_trip", "settle"])   # 1.0 ms declared
    assert calibration.compare(found, _declared(settle_ms=60.0), measured) == []


def test_a_declared_time_that_could_not_be_measured_is_not_passed_over_in_silence():
    found = SimDevice().spec()
    measured = calibration.Measured(round_trip_ms=None, settle_ms=None, repeats=5,
                                    attempted=["round_trip", "settle"],
                                    notes=["the device refused a probe pulse"])
    diffs = calibration.compare(found, _declared(settle_ms=60.0), measured)
    assert sorted(d.field for d in diffs) == ["round_trip_ms", "settle_ms"]
    assert all("could not be measured" in d.message for d in diffs)


def test_the_simulator_declared_as_hardware_is_refused_by_the_check(tmp_path):
    spec = SimDevice().spec().as_dict()
    spec["is_simulated"] = False
    spec["round_trip_ms"] = None
    path = tmp_path / "device.json"
    path.write_text(json.dumps(spec))
    report = calibration.check("sim", declared=calibration.load_declared(path), repeats=2, with_settle=False)
    assert report["agrees"] is False
    assert [d["field"] for d in report["differences"]] == ["is_simulated"]
    assert "this is a simulator" in report["differences"][0]["message"]


def test_the_check_without_a_declaration_reads_the_device_and_compares_nothing():
    report = calibration.check("sim", repeats=2, with_settle=False)
    assert report["declared"] is None and report["differences"] == [] and report["agrees"] is False
    assert report["spec"]["channel_count"] == 64
    assert report["measured"]["round_trip_ms"] > 0


@pytest.mark.parametrize("args", [["backend", "spec", "sim"], ["backend", "spec", "sim", "--json"]])
def test_the_cli_prints_a_spec(args, capsys):
    assert cli.main(args) == 0
    out = capsys.readouterr().out
    assert "cellenv-poisson-grid/1" in out


def test_the_cli_writes_a_declaration_to_correct_and_then_checks_against_it(tmp_path, capsys):
    path = tmp_path / "device.json"
    assert cli.main(["backend", "spec", "sim", "--save", str(path)]) == 0
    assert json.loads(path.read_text())["channel_count"] == 64
    assert cli.main(["backend", "check", "sim", "--declared", str(path), "--no-settle", "--repeats", "2"]) == 0
    assert f"Agrees with {path}" in capsys.readouterr().out


def test_the_cli_fails_when_the_device_is_not_what_was_declared(tmp_path, capsys):
    spec = SimDevice().spec().as_dict()
    spec["channel_count"] = 60
    spec["round_trip_ms"] = None
    path = tmp_path / "device.json"
    path.write_text(json.dumps(spec))
    assert cli.main(["backend", "check", "sim", "--declared", str(path), "--no-settle", "--repeats", "2"]) == 2
    out = capsys.readouterr().out
    assert "declared 60 channels and the device has 64" in out


def test_the_cli_says_what_to_do_when_no_declaration_was_given(capsys):
    assert cli.main(["backend", "check", "sim", "--no-settle", "--repeats", "2"]) == 0
    assert "No declaration given" in capsys.readouterr().out


def test_an_option_for_the_adapter_is_read_as_json_when_it_looks_like_json(capsys):
    assert cli.main(["backend", "spec", "sim", "-O", "seed=7", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["channel_count"] == 64


def test_a_declaration_that_is_not_readable_is_a_usage_error(tmp_path, capsys):
    bad = tmp_path / "device.json"
    bad.write_text("{not json")
    assert cli.main(["backend", "check", "sim", "--declared", str(bad), "--no-settle"]) == 2
    assert "cannot read" in capsys.readouterr().err


# ---------- the envelope decides every probe pulse ----------

def test_a_pulse_the_policy_denies_never_reaches_the_device():
    """The whole reason the guard is here: a denied probe is not delivered, and the report says so."""
    reached = []

    class Counts(SimDevice):
        def stim(self, channels, pulse):
            reached.append(list(channels))
            return super().stim(channels, pulse)

    dev = Counts()
    policy = Envelope(id="no-channel-0", blocked_channels=frozenset({0}))
    probe = calibration.probe_for(dev, policy=policy)
    median, spread, notes = calibration.round_trip(probe, repeats=3)
    assert (median, spread) == (None, None)
    assert reached == []
    assert probe.delivered == 0 and probe.denied == ["CHANNELS"]
    assert "the policy denied" in notes[0] and "CHANNELS" in notes[0]


def test_every_delivered_probe_pulse_is_admitted_recorded_and_charged():
    dev = SimDevice()
    probe = calibration.probe_for(dev, culture_id="cul_test")
    calibration.round_trip(probe, repeats=4)
    kinds = [e["kind"] for e in probe.guard.audit.entries]
    assert kinds[0] == "open" and kinds.count("stim") == 5          # 4 timed plus the warm-up
    assert kinds.count("stim_delivered") == 5
    assert probe.delivered == 5
    assert probe.guard.delivered_charge_nc == pytest.approx(calibration.PROBE.charge_nc * 5)
    assert all(e["culture"] == "cul_test" for e in probe.guard.audit.entries if "culture" in e)


def test_the_probe_waits_for_the_policys_rate_limit_instead_of_outrunning_it():
    """The device's own clock moves on between probes, so a 20 Hz limit is a wait and not a denial."""
    dev = SimDevice()
    probe = calibration.probe_for(dev, policy=Envelope(id="slow", max_pulses_per_channel_per_s=4.0))
    stamps = []
    real = dev.stim

    def stim(channels, pulse):
        stamps.append(dev.now())
        return real(channels, pulse)

    dev.stim = stim
    median, _, notes = calibration.round_trip(probe, repeats=4)
    assert notes == [] and median is not None and probe.denied == []
    assert len(stamps) == 5
    gaps = [b - a for a, b in itertools.pairwise(stamps)]
    assert all(g >= 0.25 - 1e-9 for g in gaps), gaps       # 4 a second is one every 250 ms


def test_a_lab_policy_can_only_narrow_what_a_check_may_deliver():
    dev = SimDevice()
    wide = Envelope(id="wide", max_amplitude_ua=50.0, max_width_us=400, max_charge_per_run_nc=1e6)
    probe = calibration.probe_for(dev, policy=wide)
    p = probe.guard.policy
    assert (p.max_amplitude_ua, p.max_width_us) == (1.0, 200)
    assert p.max_charge_per_run_nc == calibration.PROBE_POLICY.max_charge_per_run_nc
    assert "wide" in p.id and "cellenv-probe" in p.id


def test_a_device_with_fewer_channels_than_the_policy_narrows_it_rather_than_denying_everything():
    probe = calibration.probe_for(SimDevice(layout=Layout("tiny", tuple(grid_electrodes(2, 2, 200.0)))))
    assert probe.guard.policy.channel_count == 4


def test_the_check_reports_what_it_delivered_under_which_policy():
    report = calibration.check("sim", repeats=2, with_settle=False, culture_id="cul_x")
    d = report["delivered"]
    assert d["pulses"] == 3 and d["channel"] == 0 and d["culture"] == "cul_x"
    assert d["charge_nc"] == pytest.approx(calibration.PROBE.charge_nc * 3)
    assert d["policy"]["id"].startswith("cellenv-probe") and len(d["policy"]["digest"]) == 64
    assert report["audit"][0]["kind"] == "open"


def test_the_charge_a_check_is_about_to_spend_can_be_said_before_it_starts():
    nc = calibration.planned_charge_nc(calibration.PROBE, repeats=5, with_settle=True, settle_repeats=40)
    assert nc == pytest.approx(calibration.PROBE.charge_nc * 46)
    assert calibration.planned_charge_nc(calibration.PROBE, 5, False, 40) == pytest.approx(
        calibration.PROBE.charge_nc * 6)


# ---------- inputs that used to crash ----------

def test_a_channel_that_is_not_on_the_device_is_refused_before_anything_is_delivered():
    with pytest.raises(ValueError, match="channel 999 is not on this device"):
        calibration.check("sim", channel=999, with_settle=False)


def test_a_declaration_that_is_not_an_object_is_refused_with_a_readable_message(tmp_path):
    path = tmp_path / "d.json"
    path.write_text("[1, 2, 3]")
    with pytest.raises(ValueError, match="a JSON object"):
        calibration.load_declared(path)


def test_an_electrode_missing_a_coordinate_is_named_rather_than_raising_a_key_error(tmp_path):
    path = tmp_path / "d.json"
    path.write_text(json.dumps({"backend": "sim", "channel_count": 2,
                                "electrodes": [{"channel": 0, "x_um": 0.0, "y_um": 0.0}, {"channel": 1}]}))
    with pytest.raises(ValueError, match="electrode 1"):
        calibration.load_declared(path)


@pytest.mark.parametrize("flag", ["--settle-repeats", "--repeats"])
def test_the_cli_refuses_a_count_of_zero_instead_of_dividing_by_it(flag, capsys):
    assert cli.main(["backend", "check", "sim", flag, "0"]) == 2
    assert "at least 1" in capsys.readouterr().err


def test_the_cli_refuses_to_probe_hardware_without_a_channel_and_a_confirmation(monkeypatch, capsys):
    """Channel 0 is a default, not a decision, and a check on hardware delivers into a real culture."""
    class Hardware(SimDevice):
        def spec(self):
            spec = super().spec()
            spec.is_simulated = False
            spec.backend = "rig"
            return spec

    import cellenv.backends as backends
    monkeypatch.setattr(backends, "load_backend",
                        lambda name: type("B", (), {"open": staticmethod(lambda **kw: Hardware(**kw))}))
    with pytest.raises(ValueError, match="--channel"):
        calibration.check("sim", with_settle=False)
    with pytest.raises(ValueError, match="--yes"):
        calibration.check("sim", channel=3, with_settle=False)
    report = calibration.check("sim", channel=3, with_settle=False, confirmed=True)
    assert report["delivered"]["channel"] == 3


def test_the_cli_says_what_it_is_about_to_deliver_before_it_delivers_it(capsys):
    assert cli.main(["backend", "check", "sim", "--repeats", "2", "--no-settle"]) == 0
    out = capsys.readouterr().out
    assert "Probing channel 0 on sim" in out and "3 pulses" in out and "nC in all" in out
    assert "each one through the envelope" in out
    assert "delivered      3 pulses" in out


def test_the_cli_shows_settling_as_a_lower_bound(capsys):
    assert cli.main(["backend", "check", "sim", "--repeats", "1", "--settle-repeats", "10"]) == 0
    out = capsys.readouterr().out
    assert "settling   at least" in out


def test_the_cli_writes_the_probes_audit_chain_where_it_is_asked_to(tmp_path, capsys):
    path = tmp_path / "probe.jsonl"
    assert cli.main(["backend", "check", "sim", "--repeats", "2", "--no-settle",
                     "--culture", "cul_a", "--audit", str(path)]) == 0
    lines = [json.loads(line) for line in path.read_text().splitlines()]
    assert [line["kind"] for line in lines][:2] == ["open", "stim"]
    assert verify_chain(lines) is None                  # None means the chain is intact
    assert f"audit chain written to {path}" in capsys.readouterr().out


def test_the_cli_refuses_a_policy_file_that_is_not_there(capsys):
    assert cli.main(["backend", "check", "sim", "--policy", "/nope/policy.json"]) == 2
    assert "policy file not found" in capsys.readouterr().err


def test_a_policy_that_blocks_the_probed_channel_is_reported_not_worked_around(tmp_path, capsys):
    path = tmp_path / "p.json"
    path.write_text(json.dumps({"spec": "cellenv-envelope/1", "id": "lab", "blocked_channels": [0]}))
    assert cli.main(["backend", "check", "sim", "--policy", str(path), "--repeats", "2", "--no-settle"]) == 2
    out = capsys.readouterr().out
    assert "delivered      0 pulses" in out and "denied" in out and "--channel" in out


# ---------- what a second review found ----------

def test_a_cultures_daily_charge_carries_across_checks(tmp_path):
    """`run` keeps a culture's day in a ledger on disk, and a check that forgot it would hand the culture
    its daily cap again every time the command is run."""
    from cellenv.envelope import CultureStore

    ledger = str(tmp_path / "culture-charge.jsonl")
    policy = Envelope(id="daycap", max_charge_per_culture_day_nc=3.0)
    spent = []
    for _ in range(3):
        report = calibration.check("sim", policy=policy, culture_id="cul_day", repeats=2, with_settle=False,
                                   store=CultureStore(ledger))
        spent.append(report["delivered"]["charge_nc"])
    assert spent[0] == pytest.approx(1.2) and spent[1] == pytest.approx(1.2)
    assert sum(spent) <= 3.0                       # the cap holds across the three commands, not within one
    assert spent[2] < 1.2                          # the third stops on CULTURE_BUDGET


def test_a_device_that_says_it_is_hardware_needs_a_confirmation_whatever_its_spec_says(monkeypatch):
    """A spec that claims a simulator does not make it one; either source saying hardware is enough."""
    class LiesInItsSpec(SimDevice):
        is_simulated = False                        # the device itself knows better

    import cellenv.backends as backends
    monkeypatch.setattr(backends, "load_backend",
                        lambda name: type("B", (), {"open": staticmethod(lambda **kw: LiesInItsSpec(**kw))}))
    with pytest.raises(ValueError, match="--channel"):
        calibration.check("sim", with_settle=False)
    with pytest.raises(ValueError, match="--yes"):
        calibration.check("sim", channel=2, with_settle=False)
    assert calibration.check("sim", channel=2, with_settle=False, confirmed=True)["delivered"]["pulses"] == 6


def test_a_check_that_cannot_finish_within_the_charge_budget_does_not_start():
    with pytest.raises(ValueError, match="would stop part way"):
        calibration.check("sim", settle_repeats=400)


def test_the_cli_refuses_a_check_that_would_run_out_of_charge_before_it_delivers_anything(capsys):
    assert cli.main(["backend", "check", "sim", "--settle-repeats", "400"]) == 2
    out = capsys.readouterr()
    assert "would stop part way" in out.err
    assert "Probing channel" not in out.out          # said before anything is printed about delivering


@pytest.mark.parametrize("window", ["0", "-1"])
def test_the_cli_refuses_a_settling_window_that_is_not_a_window(window, capsys):
    assert cli.main(["backend", "check", "sim", "--settle-window", window]) == 2
    assert "longer than 0" in capsys.readouterr().err


def test_a_settling_window_shorter_than_two_bins_is_refused_rather_than_measured():
    with pytest.raises(ValueError, match="at least two bins"):
        calibration.settle(calibration.probe_for(SimDevice()), window_s=0.005, bin_s=0.01)


def test_a_rate_limit_the_devices_clock_rounds_is_still_waited_out():
    """The simulator rounds an observation up to its bin, so one wait can land a hair short of the gap."""
    dev = SimDevice()
    probe = calibration.probe_for(dev, policy=Envelope(id="slow3", max_pulses_per_channel_per_s=3.0))
    median, _, notes = calibration.round_trip(probe, repeats=3)
    assert notes == [] and median is not None and probe.denied == []
    assert probe.delivered == 4


def test_a_check_the_policy_denied_outright_does_not_look_like_a_pass_to_a_script(tmp_path, capsys):
    path = tmp_path / "p.json"
    path.write_text(json.dumps({"spec": "cellenv-envelope/1", "id": "lab", "blocked_channels": [0]}))
    code = cli.main(["backend", "check", "sim", "--policy", str(path), "--repeats", "2", "--no-settle"])
    assert code == 2                                 # nothing was delivered, so nothing was checked
    assert "delivered      0 pulses" in capsys.readouterr().out


def test_the_cli_says_so_when_a_daily_cap_has_no_culture_to_keep_it_for(tmp_path, capsys):
    path = tmp_path / "p.json"
    path.write_text(json.dumps({"spec": "cellenv-envelope/1", "id": "lab",
                                "max_charge_per_culture_day_nc": 500.0}))
    assert cli.main(["backend", "check", "sim", "--policy", str(path), "--repeats", "1", "--no-settle"]) == 0
    assert "no --culture was named" in capsys.readouterr().err


def test_a_timing_that_was_tried_and_did_not_come_back_is_not_an_exit_code_of_zero(tmp_path, capsys):
    """Half a round trip measured before the day's charge ran out is not a check that passed."""
    path = tmp_path / "p.json"
    path.write_text(json.dumps({"spec": "cellenv-envelope/1", "id": "daycap",
                                "max_charge_per_culture_day_nc": 1.0}))
    code = cli.main(["backend", "check", "sim", "--policy", str(path), "--culture", "cul_b",
                     "--out", str(tmp_path / "runs"), "--repeats", "5", "--no-settle"])
    assert code == 2
    out = capsys.readouterr().out
    assert "CULTURE_BUDGET" in out
    assert "--channel" not in out.split("denied")[-1]    # another channel would not help a spent budget


def test_a_settling_window_shorter_than_two_bins_is_refused_before_any_pulse_is_delivered():
    with pytest.raises(ValueError, match="at least two bins"):
        calibration.check("sim", settle_window_s=0.005)


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_a_settling_window_that_is_not_a_length_of_time_is_said_to_be_one(bad):
    with pytest.raises(ValueError, match="not a length of time"):
        calibration.check("sim", settle_window_s=bad)


def test_a_check_that_measured_everything_it_tried_says_so():
    assert calibration.check("sim", repeats=2, with_settle=False)["measured_everything_tried"] is True
    assert cli.main(["backend", "check", "sim", "--repeats", "2", "--no-settle"]) == 0


class _Unlisted(SimDevice):
    """A device that says it is hardware and does not list stim among its calls -- an adapter's mistake."""
    def __init__(self, **kw):
        super().__init__(**kw)
        self.calls: list | None = ["observe", "record", "close"]
        self.is_simulated = False
        self.stimmed = 0

    def stim(self, channels, pulse):
        self.stimmed += 1
        return super().stim(channels, pulse)

    def spec(self) -> DeviceSpec:
        s = super().spec()
        s.is_simulated, s.calls = False, self.calls
        return s


@pytest.mark.parametrize("calls", [["observe", "record", "close"], [], None, ["Stim", "observe"]])
def test_a_check_never_stimulates_a_device_that_does_not_list_stim(monkeypatch, capsys, calls):
    """An adapter that forgot to list its calls must not be probed on the strength of our guess.

    The confirmation is waived for a device that cannot deliver, so the pulses have to be waived with it:
    waiving one without the other would mean a real rig gets probed without a yes behind it.
    """
    made = {}

    class _Backend:
        name = "unlisted"

        def open(self, **options):
            made["device"] = _Unlisted(**options)
            made["device"].calls = calls
            return made["device"]

    monkeypatch.setattr("cellenv.backends.load_backend", lambda name: _Backend())
    code = cli.main(["backend", "check", "unlisted"])
    out = capsys.readouterr().out
    assert made["device"].stimmed == 0              # nothing was delivered, and nothing was confirmed either
    assert code == 2                                # so neither timing could be measured
    assert "does not list stim" in out
    assert "round trip not measured" in out


def test_a_check_of_a_device_that_lists_stim_still_asks_for_a_confirmation(monkeypatch, capsys):
    """The other half of it: a hardware device that can stimulate waits for --channel and --yes."""
    made = {}

    class _Backend:
        name = "listed"

        def open(self, **options):
            made["device"] = _Unlisted(**options)
            made["device"].calls = ["observe", "stim", "record", "close"]
            return made["device"]

    monkeypatch.setattr("cellenv.backends.load_backend", lambda name: _Backend())
    assert cli.main(["backend", "check", "listed"]) == 2
    assert "name the channel to probe" in capsys.readouterr().err
    assert made["device"].stimmed == 0

    assert cli.main(["backend", "check", "listed", "--channel", "3"]) == 2
    assert "confirm the probe with --yes" in capsys.readouterr().err
    assert made["device"].stimmed == 0

    assert cli.main(["backend", "check", "listed", "--channel", "3", "--yes", "--no-settle"]) == 0
    assert made["device"].stimmed > 0               # named, confirmed, and then measured


def test_a_bug_inside_a_check_is_not_dressed_up_as_the_operator_s_typo(monkeypatch):
    """Only opening the device reads a TypeError as bad input; past that it is ours or the adapter's."""
    class _Broken(SimDevice):
        def spec(self):
            raise TypeError("spec() missing 1 required positional argument: 'units'")

    class _Backend:
        name = "broken"

        def open(self, **options):
            return _Broken(**options)

    monkeypatch.setattr("cellenv.backends.load_backend", lambda name: _Backend())
    with pytest.raises(TypeError, match="required positional argument"):
        calibration.check("broken", with_settle=False)
    with pytest.raises(TypeError):          # and the CLI does not turn it into "bad option" either
        cli.main(["backend", "check", "broken", "--no-settle"])
