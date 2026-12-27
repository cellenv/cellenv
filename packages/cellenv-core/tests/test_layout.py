"""Electrode layouts, and the simulator wearing them."""
from __future__ import annotations

import json

import numpy as np
import pytest

from cellenv import cli, layout
from cellenv.backends.sim import SimDevice
from cellenv.device import grid_electrodes
from cellenv.envelope import Pulse

PULSE = Pulse(width_us=200, amplitude_ua=2.0)


def _neighbours(lay: layout.Layout, channel: int) -> int:
    """How many other sites hear a pulse on this one, by the layout's own coupling."""
    w = lay.coupling(0.35)[channel]
    return int((w > 0).sum()) - 1


def test_every_named_layout_numbers_its_sites_from_zero_and_knows_its_pitch():
    expected = {"grid-8x8": (64, 200.0), "mea-60": (60, 200.0), "hd-16x16": (256, 17.5),
                "hex-61": (61, 100.0), "probe-32": (32, 50.0)}
    assert set(layout.LAYOUTS) == set(expected)
    for name, (count, pitch) in expected.items():
        lay = layout.LAYOUTS[name]
        assert (lay.channel_count, lay.pitch_um) == (count, pitch), name
        assert [e.channel for e in lay.electrodes] == list(range(count)), name
        assert lay.description


def test_the_default_layout_is_the_grid_templates_were_written_against():
    assert layout.DEFAULT == "grid-8x8"
    assert list(layout.LAYOUTS["grid-8x8"].electrodes) == grid_electrodes(8, 8, 200.0)


def test_the_sixty_channel_array_keeps_the_grid_and_leaves_a_gap_where_each_corner_was():
    sites = {(e.x_um, e.y_um) for e in layout.LAYOUTS["mea-60"].electrodes}
    corners = {(0.0, 0.0), (1400.0, 0.0), (0.0, 1400.0), (1400.0, 1400.0)}
    assert not (sites & corners)                      # the four corners are not there
    assert len(sites) == 60
    assert (200.0, 0.0) in sites and (1200.0, 1400.0) in sites


def test_geometry_decides_how_many_sites_hear_a_pulse():
    """The whole point of a layout: a site's neighbours are a fact about the array, not about the code."""
    assert _neighbours(layout.LAYOUTS["grid-8x8"], 27) == 8       # a square grid, diagonals included
    assert _neighbours(layout.LAYOUTS["hex-61"], 0) == 6          # a hexagonal array
    assert _neighbours(layout.LAYOUTS["probe-32"], 5) == 2        # a shank: one site either side
    assert _neighbours(layout.LAYOUTS["grid-8x8"], 0) == 3        # a corner hears fewer
    assert _neighbours(layout.LAYOUTS["hd-16x16"], 17) == 8       # the same shape at a tenth of the pitch


def test_reach_is_counted_in_pitches_so_it_means_the_same_on_every_array():
    dense, coarse = layout.LAYOUTS["hd-16x16"], layout.LAYOUTS["grid-8x8"]
    assert (dense.coupling(0.5, reach=1.5)[17] > 0).sum() == (coarse.coupling(0.5, reach=1.5)[9] > 0).sum()
    wide = coarse.coupling(0.5, reach=2.5)[27]
    assert (wide > 0).sum() - 1 > 8                               # further out, more sites hear it


def test_a_layout_read_from_a_device_spec_is_the_geometry_of_that_rig(tmp_path, capsys):
    path = tmp_path / "rig.json"
    assert cli.main(["backend", "spec", "sim", "-O", "layout=hex-61", "--save", str(path)]) == 0
    capsys.readouterr()
    lay = layout.get(str(path))
    assert lay.channel_count == 61 and lay.pitch_um == 100.0
    assert "read from" in lay.description
    assert lay.electrodes == layout.LAYOUTS["hex-61"].electrodes


def test_a_declaration_whose_channels_are_not_zero_upwards_keeps_its_order_and_says_so(tmp_path):
    path = tmp_path / "skips.json"
    path.write_text(json.dumps({"model": "rig/1", "channel_count": 3, "electrodes": [
        {"channel": 1, "x_um": 0.0, "y_um": 0.0}, {"channel": 2, "x_um": 50.0, "y_um": 0.0},
        {"channel": 9, "x_um": 100.0, "y_um": 0.0}]}))
    lay = layout.from_file(path)
    assert [e.channel for e in lay.electrodes] == [0, 1, 2]
    assert [e.x_um for e in lay.electrodes] == [0.0, 50.0, 100.0]
    assert "renumbered" in lay.description


@pytest.mark.parametrize(("raw", "message"), [
    ({"channel_count": 4}, "no electrodes"),
    ({"electrodes": [{"channel": 0, "x_um": 0.0}]}, "every electrode needs"),
])
def test_a_file_that_holds_no_layout_says_what_is_missing(tmp_path, raw, message):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match=message):
        layout.from_file(path)


def test_an_unknown_layout_name_lists_the_ones_there_are():
    with pytest.raises(LookupError, match="hex-61"):
        layout.get("mea-120")


# ---------- the simulator on another array ----------

def test_the_simulator_on_the_default_array_is_the_device_it_always_was():
    spec = SimDevice().spec()
    assert (spec.model, spec.channel_count) == ("cellenv-poisson-grid/1", 64)
    assert spec.electrodes == grid_electrodes(8, 8, 200.0)
    assert spec.calls == ["stim", "observe", "record", "close"]


@pytest.mark.parametrize(("name", "count"), [("mea-60", 60), ("hex-61", 61), ("probe-32", 32)])
def test_the_simulator_wears_the_array_it_is_opened_with(name, count):
    dev = SimDevice(layout=name)
    spec = dev.spec()
    assert dev.channel_count == count == spec.channel_count
    assert spec.model == f"cellenv-poisson-{name}/1"
    assert dev.info()["layout"] == name
    assert spec.electrodes == list(layout.LAYOUTS[name].electrodes)
    assert len(dev.observe(0.05).counts) == count


def _loudest(dev: SimDevice, channel: int, how_many: int) -> set[int]:
    """The sites that gained the most in the 20 ms after a pulse, against the same window without one."""
    before = np.zeros(dev.channel_count)
    for _ in range(20):
        before += dev.observe(0.02).counts
    after = np.zeros(dev.channel_count)
    for _ in range(20):
        dev.stim([channel], PULSE)
        after += dev.observe(0.02).counts
        dev.observe(0.2)
    gain = after - before
    return set(np.argsort(gain)[-how_many:].tolist())


def test_a_pulse_is_felt_by_the_sites_the_array_puts_next_to_it():
    """Not a list of indices: the hexagonal array's six neighbours are at the positions it says they are."""
    # The centre and its ring of six: on a hexagonal array that is the whole neighbourhood of a site.
    assert _loudest(SimDevice(seed=4, layout="hex-61"), 0, 7) == {0, 1, 2, 3, 4, 5, 6}
    # A shank has one site either side, however many sites the array has in all.
    assert _loudest(SimDevice(seed=4, layout="probe-32"), 10, 3) == {9, 10, 11}
    # And the square grid is the 3x3 block around the pulse, diagonals included.
    assert _loudest(SimDevice(seed=4, layout="grid-8x8"), 27, 9) == {18, 19, 20, 26, 27, 28, 34, 35, 36}


def test_a_run_on_another_array_records_that_array(tmp_path, capsys):
    assert cli.main(["run", "baseline", "-p", '{"duration_s": 0.5}', "--backend", "sim",
                     "-O", "layout=probe-32", "--out", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "32 values" in out


def test_a_dense_array_still_stimulates_only_what_the_envelope_allows(tmp_path, capsys):
    """Documented in docs/cli.md: the array decides who hears a pulse, the envelope who may be given one."""
    code = cli.main(["run", "stim_response", "-p", '{"channels":[200],"trials":1}', "--backend", "sim",
                     "-O", "layout=hd-16x16", "--out", str(tmp_path / "runs")])
    seen = capsys.readouterr()
    assert code != 0                                           # 256 sites, and an envelope of 64 channels
    assert "channels out of range" in seen.out + seen.err
    assert SimDevice(layout="hd-16x16").channel_count == 256   # all of which can be observed


@pytest.mark.parametrize(("option", "message"), [
    (["-O", "layout=99"], "a layout is named or a path"),
    (["-O", "foo=1"], "it takes seed, realtime"),
])
def test_an_option_the_adapter_cannot_take_is_a_line_and_not_a_traceback(capsys, option, message):
    assert cli.main(["backend", "spec", "sim", *option]) == 2
    assert message in capsys.readouterr().err


@pytest.mark.parametrize(("option", "message"), [
    (["-O", "seed=abc"], "could not be opened with seed='abc'"),
    (["-O", "spread=abc"], "could not be opened with spread='abc'"),
])
def test_an_option_whose_value_is_wrong_is_also_a_line(capsys, option, message):
    """The name was right and the value was not, which the operator can only see if we say which value."""
    assert cli.main(["backend", "spec", "sim", *option]) == 2
    err = capsys.readouterr().err
    assert message in err and "it takes seed" in err


def test_a_run_names_the_options_the_adapter_takes_too(tmp_path, capsys):
    assert cli.main(["run", "baseline", "--backend", "sim", "-O", "foo=1",
                     "--out", str(tmp_path / "runs")]) != 0
    assert "it takes seed, realtime" in capsys.readouterr().out
