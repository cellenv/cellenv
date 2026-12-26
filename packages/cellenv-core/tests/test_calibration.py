"""What a device says about itself, what is measured on it, and what the lab declared."""
from __future__ import annotations

import json

import pytest

from cellenv import calibration, cli
from cellenv.backends.sim import SimDevice
from cellenv.device import DeviceSpec, Electrode, grid_electrodes, spec_of
from cellenv.envelope import Pulse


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
    median, spread, notes = calibration.round_trip(dev, repeats=8)
    assert notes == []
    assert 0 < median < 50          # a simulator on any machine this runs on
    assert spread < 10 * median + 5   # the untimed warm-up call keeps the first one out of the spread


def test_a_device_that_refuses_a_pulse_is_reported_and_not_raised():
    class Refuses(SimDevice):
        def stim(self, channels, pulse):
            raise RuntimeError("stimulation is disabled on this device")

    median, spread, notes = calibration.round_trip(Refuses(), repeats=2)
    assert (median, spread) == (None, None)
    assert "stimulation is disabled" in notes[0]
    settle_ms, notes = calibration.settle(Refuses(), repeats=2)
    assert settle_ms is None and "stimulation is disabled" in notes[0]


@pytest.mark.parametrize("seed", [0, 3, 7, 11, 21])
def test_settling_on_the_simulator_is_no_longer_than_the_decay_its_model_declares(seed):
    """The measurement is a lower bound (see settle's docstring), so it may come in short of the model's
    three time constants, but a device that settled slower than it declares is what must not pass."""
    dev = SimDevice(seed=seed)
    declared = dev.spec().settle_ms                     # three time constants of the evoked decay
    measured, notes = calibration.settle(dev)
    assert measured is not None, notes
    assert 10.0 <= measured <= declared + 15.0, f"{measured} ms measured against {declared} ms declared"
    assert calibration.compare(dev.spec(), _declared(round_trip_ms=None),
                               calibration.Measured(settle_ms=measured, attempted=["settle"])) == []


def test_a_pulse_that_evokes_nothing_is_said_so_rather_than_answered_with_a_number():
    dev = SimDevice(seed=1)
    measured, notes = calibration.settle(dev, pulse=Pulse(width_us=200, amplitude_ua=0.0), repeats=10)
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
    measured, notes = calibration.settle(dev)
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
