"""The film: where the holes land, and what is refused rather than quietly moved."""
from __future__ import annotations

import math

import pytest

from cellenv import layout as layouts
from cellenv.film import Film, FilmError, Hole, Placement, differences, fill, film_from_dict, place, placement_from_dict

GRID = layouts.get("grid-8x8")


def film(*holes: tuple[str, str, str, float, float]) -> Film:
    return Film(tuple(Hole(*h) for h in holes))


def test_a_film_is_read_or_refused_with_the_holes_it_is_about():
    f = film_from_dict({"holes": [{"id": "s1", "param": "channels", "role": "stim", "x_um": -200, "y_um": 0}]})
    assert f.holes[0].id == "s1" and f.params == ("channels",)
    with pytest.raises(FilmError, match="at least one hole"):
        film_from_dict({"holes": []})
    with pytest.raises(FilmError, match="does not say which parameter"):
        film_from_dict({"holes": [{"id": "s1", "role": "stim", "x_um": 0, "y_um": 0}]})
    with pytest.raises(FilmError) as bad:
        film_from_dict({"holes": [{"id": "s1", "param": "channels", "role": "listen", "x_um": 0, "y_um": 0}]})
    assert bad.value.holes == ("s1",)
    with pytest.raises(FilmError, match="two holes are called"):
        film_from_dict({"holes": [{"id": "s1", "param": "channels", "role": "stim", "x_um": 0, "y_um": 0},
                                  {"id": "s1", "param": "channels", "role": "stim", "x_um": 200, "y_um": 0}]})


def test_a_hole_lands_on_the_nearest_electrode_and_the_distance_is_recorded():
    f = film(("s1", "channels", "stim", 0.0, 0.0), ("o1", "sense_channels", "observe", 200.0, 0.0))
    # the grid runs from (0,0) with a 200 um pitch: laid at (400, 400) the holes sit on two sites exactly
    sites = place(f, Placement(400, 400), GRID.electrodes)
    assert [(s.id, s.channel, s.error_um) for s in sites] == [("s1", 18, 0.0), ("o1", 19, 0.0)]
    # 40 um off centre is still that electrode, and the error says how far off it was
    off = place(f, Placement(440, 400), GRID.electrodes)
    assert [(s.channel, s.error_um) for s in off] == [(18, 40.0), (19, 40.0)]


def test_a_turn_goes_from_the_x_axis_towards_the_y_axis():
    f = film(("s1", "channels", "stim", 200.0, 0.0))
    turned = place(f, Placement(400, 400, 90), GRID.electrodes)
    # a quarter turn takes (200, 0) to (0, 200), so the hole lands one site further along y, not x
    assert turned[0].channel == GRID.electrodes[26].channel
    assert math.isclose(turned[0].error_um, 0.0, abs_tol=1e-6)


def test_a_hole_moved_on_its_own_moves_before_the_film_turns():
    f = film(("s1", "channels", "stim", 0.0, 0.0))
    moved = place(f, Placement(400, 400, 90, {"s1": (200.0, 0.0)}), GRID.electrodes)
    assert moved[0].channel == GRID.electrodes[26].channel     # the step turned with the film


def test_two_holes_on_one_electrode_are_refused_and_named():
    f = film(("s1", "channels", "stim", 0.0, 0.0), ("s2", "channels", "stim", 20.0, 0.0))
    with pytest.raises(FilmError) as bad:
        place(f, Placement(400, 400), GRID.electrodes)
    assert bad.value.holes == ("s1", "s2")
    assert "one electrode" in str(bad.value)


def test_the_same_distance_goes_to_the_lower_channel():
    f = film(("s1", "channels", "stim", 0.0, 0.0))
    # halfway between channel 0 and channel 1 of the first row
    sites = place(f, Placement(100, 0), GRID.electrodes)
    assert sites[0].channel == 0


def test_a_device_with_no_geometry_takes_no_film():
    with pytest.raises(FilmError, match="where its electrodes are"):
        place(film(("s1", "channels", "stim", 0.0, 0.0)), Placement(), [])


def test_the_holes_fill_the_parameters_in_their_own_order():
    f = film(("b", "input_channels", "stim", 200.0, 0.0), ("a", "input_channels", "stim", 0.0, 0.0),
             ("o", "sense_channels", "observe", 400.0, 0.0))
    sites = place(f, Placement(0, 0), GRID.electrodes)
    got = fill({"trials": 4}, f, sites)
    assert got["input_channels"] == [1, 0]          # the film's order, not sorted
    assert got["sense_channels"] == [2]
    assert got["trials"] == 4


def test_a_placement_is_read_against_its_film():
    f = film(("s1", "channels", "stim", 0.0, 0.0))
    p = placement_from_dict({"x_um": 10, "y_um": 20, "rotation_deg": 45, "moved": {"s1": {"dx_um": 1, "dy_um": 2}}}, f)
    assert (p.x_um, p.y_um, p.rotation_deg) == (10.0, 20.0, 45.0)
    assert p.moved == {"s1": (1.0, 2.0)}
    with pytest.raises(FilmError, match="where it sits"):
        placement_from_dict(None, f)
    assert Placement().as_dict() == {"x_um": 0.0, "y_um": 0.0, "rotation_deg": 0.0}
    with pytest.raises(FilmError) as bad:
        placement_from_dict({"x_um": 0.0, "y_um": 0.0, "moved": {"nope": {"dx_um": 1}}}, f)
    assert bad.value.holes == ("nope",)


def test_a_client_that_worked_out_other_channels_is_told_which_holes_disagree():
    f = film(("s1", "channels", "stim", 0.0, 0.0), ("o1", "sense_channels", "observe", 200.0, 0.0))
    mine = place(f, Placement(400, 400), GRID.electrodes)
    assert differences(mine, None) == []
    assert differences(mine, [{"id": "s1", "channel": 18}, {"id": "o1", "channel": 19}]) == []
    assert differences(mine, [{"id": "s1", "channel": 18, "error_um": 0.1}, {"id": "o1", "channel": 19}]) == []
    out = differences(mine, [{"id": "s1", "channel": 17}, {"id": "o1", "channel": 19}])
    assert out == [("s1", "s1 is on channel 18 here and channel 17 in the placement")]
    assert differences(mine, [{"id": "s1", "channel": 18}]) == [("o1", "o1 is on channel 19 here and is not in the placement")]
    # A placement whose shape is wrong is not about any one hole, so it carries no hole id to mark
    assert differences(mine, "nonsense") == [("", "the sites of a placement are a list")]
    assert [h for h, _ in differences(mine, [{"id": "nope", "channel": 1}])] == ["s1", "o1", "nope"]


def test_a_film_is_placed_the_same_way_on_a_hexagonal_array():
    hexa = layouts.get("hex-61")
    f = film(("s1", "channels", "stim", 0.0, 0.0), ("o1", "sense_channels", "observe", 100.0, 0.0))
    sites = place(f, Placement(0, 0), hexa.electrodes)
    assert len({s.channel for s in sites}) == 2
    assert all(s.error_um < 50 for s in sites)


def _fixture() -> dict:
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parents[3]
    return json.loads((root / "tests/fixtures/film-cases.json").read_text())


def _cases() -> list[dict]:
    return _fixture()["cases"]


@pytest.mark.parametrize("case", _cases(), ids=lambda c: c["name"])
def test_the_cases_the_console_reads_too(case):
    """One file of cases, read here and by the console's own tests, so the two cannot drift apart.

    A film is placed twice for every run -- once to draw it and once to decide with it -- and a server that
    picks another electrode than the picture showed refuses a submission that was drawn correctly. These
    are the cases where that could happen: a turn whose arithmetic does not come out evenly, a hole exactly
    between two sites, an array whose rows are offset.
    """
    from cellenv.device import Electrode
    written = _fixture()["arrays"][case["array"]]["electrodes"]
    f = film_from_dict({"holes": case["film"]})
    spot = placement_from_dict(case["placement"], f)
    sites = [Electrode(int(e["channel"]), float(e["x_um"]), float(e["y_um"])) for e in written]
    if case.get("refused"):
        with pytest.raises(FilmError) as bad:
            place(f, spot, sites)
        assert list(bad.value.holes) == case["refused"]
        return
    got = place(f, spot, sites)
    assert [s.id for s in got] == [w["id"] for w in case["sites"]]
    assert [s.channel for s in got] == [w["channel"] for w in case["sites"]]
    for mine, want in zip(got, case["sites"], strict=True):
        assert abs(mine.error_um - want["error_um"]) <= 0.01


def test_the_arrays_in_the_cases_are_the_arrays_cellenv_ships():
    """The fixture holds the geometry so both languages read one copy; this is what keeps it honest."""
    for name, written in _fixture()["arrays"].items():
        theirs = layouts.get(name).electrodes
        assert len(written["electrodes"]) == len(theirs)
        for mine, e in zip(written["electrodes"], theirs, strict=True):
            assert mine["channel"] == e.channel
            assert abs(mine["x_um"] - e.x_um) < 1e-6 and abs(mine["y_um"] - e.y_um) < 1e-6


def test_a_parameter_that_takes_one_channel_is_filled_with_one(tmp_path=None):
    """A check stimulates a single electrode, so a film of one hole has to be able to fill it."""
    f = film(("s1", "channel", "stim", 0.0, 0.0))
    sites = place(f, Placement(400, 400), GRID.electrodes)
    assert fill({}, f, sites, ["channel"]) == {"channel": 18}
    assert fill({}, f, sites) == {"channel": [18]}


def test_a_placement_with_no_position_is_refused_rather_than_laid_in_a_corner():
    # The array's origin is a corner. A placement that says nothing would put the run there, on electrodes
    # nobody chose, so it is refused instead.
    film = film_from_dict({"holes": [{"id": "h1", "param": "channels", "role": "stim", "x_um": 0, "y_um": 0}]})
    with pytest.raises(FilmError, match="where the film sits"):
        placement_from_dict({}, film)
    with pytest.raises(FilmError, match="y_um"):
        placement_from_dict({"x_um": 100.0}, film)
    assert placement_from_dict({"x_um": 100.0, "y_um": 200.0}, film).rotation_deg == 0.0


def test_true_is_not_a_distance():
    # Python counts True as 1, so a position written as `true` would otherwise be read as one micrometre.
    with pytest.raises(FilmError, match="position"):
        film_from_dict({"holes": [{"id": "h1", "param": "channels", "role": "stim", "x_um": True, "y_um": 0}]})
    film = film_from_dict({"holes": [{"id": "h1", "param": "channels", "role": "stim", "x_um": 0, "y_um": 0}]})
    with pytest.raises(FilmError, match="numbers"):
        placement_from_dict({"x_um": True, "y_um": 0.0}, film)
    with pytest.raises(FilmError, match="micrometres"):
        placement_from_dict({"x_um": 0.0, "y_um": 0.0, "moved": {"h1": {"dx_um": True, "dy_um": 0}}}, film)


def test_two_holes_in_one_spot_are_refused_while_the_film_is_written():
    # Wherever such a film is laid, both holes land on one electrode. Saying so here is the difference
    # between a film that cannot be written and a study that refuses every run under it.
    with pytest.raises(FilmError, match="already sits"):
        film_from_dict({"holes": [{"id": "h1", "param": "channels", "role": "stim", "x_um": 0, "y_um": 0},
                                  {"id": "h2", "param": "channels", "role": "stim", "x_um": 0, "y_um": 0}]})
