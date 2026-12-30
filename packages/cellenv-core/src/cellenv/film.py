"""A film: where the holes sit, so one plan can run on arrays that number their channels differently.

A study that names channel 27 names a place on one array and nowhere in particular on another. A film
names the holes instead -- a position in micrometres and what the hole is for -- and the channel numbers
are worked out from the array the run was assigned to. Two labs with different rigs can then register the
same plan, and a reader of either run can see which electrode each hole actually sat on and how far off it
was.

The calculation is here, in one place, because the console draws the film and the server decides with it,
and a film that is drawn one way and admitted another is worse than no film at all. The console sends what
it worked out, the server works it out again from the array's own coordinates, and a disagreement is a
refusal rather than a silent move to a different electrode.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .device import Electrode

ROLES = ("stim", "observe")
"""What a hole is for. A stimulation hole is where a pulse goes; an observation hole only listens."""

TIE_UM = 0.001
"""Two electrodes this close to equally distant are a tie, and the lower channel wins.

The same film is placed by this code and again by a console written in another language, and a turn of
37 degrees does not come out to the last place in both. Without a tolerance the two pick different
electrodes for a hole that sits exactly between two of them, and the server refuses a submission that was
drawn correctly. A micrometre's thousandth is far below anything an array can tell apart."""


class FilmError(ValueError):
    """A film or a placement that cannot be used, naming the holes it is about.

    `holes` is what a screen needs to mark the problem on the picture rather than in a sentence, so every
    refusal that is about particular holes carries their ids, in the film's own order.
    """

    def __init__(self, message: str, holes: tuple[str, ...] | list[str] = ()) -> None:
        super().__init__(message)
        self.holes = tuple(holes)


@dataclass(frozen=True)
class Hole:
    """One hole of the film: where it sits when the film is unmoved, and which parameter it fills."""
    id: str
    param: str
    role: str
    x_um: float
    y_um: float


@dataclass(frozen=True)
class Film:
    """The holes of one film, in the order their channels are passed to the template."""
    holes: tuple[Hole, ...]

    def as_dict(self) -> dict:
        return {"holes": [{"id": h.id, "param": h.param, "role": h.role, "x_um": h.x_um, "y_um": h.y_um}
                          for h in self.holes]}

    @property
    def params(self) -> tuple[str, ...]:
        """The parameters this film fills, in the order they are first named."""
        seen: dict[str, None] = {}
        for h in self.holes:
            seen.setdefault(h.param, None)
        return tuple(seen)


@dataclass(frozen=True)
class Placement:
    """Where the film was laid on the array: the whole film, plus any hole moved on its own."""
    x_um: float = 0.0
    y_um: float = 0.0
    rotation_deg: float = 0.0
    moved: dict[str, tuple[float, float]] | None = None

    def as_dict(self) -> dict:
        out: dict = {"x_um": self.x_um, "y_um": self.y_um, "rotation_deg": self.rotation_deg}
        if self.moved:
            out["moved"] = {k: {"dx_um": v[0], "dy_um": v[1]} for k, v in self.moved.items()}
        return out


@dataclass(frozen=True)
class Site:
    """Where one hole ended up: the electrode it was matched to and how far from its centre it sat."""
    id: str
    channel: int
    error_um: float

    def as_dict(self) -> dict:
        return {"id": self.id, "channel": self.channel, "error_um": self.error_um}


def film_from_dict(data: object) -> Film:
    """Read a film, refusing a shape that cannot be drawn or filled rather than guessing at it."""
    if not isinstance(data, dict):
        raise FilmError("a film is an object with a list of holes")
    raw = data.get("holes")
    if not isinstance(raw, list) or not raw:
        raise FilmError("a film names at least one hole")
    unknown = sorted(set(data) - {"holes"})
    if unknown:
        raise FilmError(f"a film has holes and nothing else; this one also names {', '.join(unknown)}")
    holes: list[Hole] = []
    seen: set[str] = set()
    for i, h in enumerate(raw):
        if not isinstance(h, dict):
            raise FilmError(f"hole {i + 1} is not an object")
        extra = sorted(set(h) - {"id", "param", "role", "x_um", "y_um"})
        if extra:
            raise FilmError(f"hole {i + 1} names {', '.join(extra)}, which is not part of a hole")
        hid, param, role = h.get("id"), h.get("param"), h.get("role")
        if not isinstance(hid, str) or not hid.strip():
            raise FilmError(f"hole {i + 1} has no id")
        if hid in seen:
            raise FilmError(f"two holes are called {hid!r}", [hid])
        seen.add(hid)
        if not isinstance(param, str) or not param.strip():
            raise FilmError(f"hole {hid!r} does not say which parameter it fills", [hid])
        if role not in ROLES:
            raise FilmError(f"hole {hid!r} is {role!r}, and a hole is one of {', '.join(ROLES)}", [hid])
        try:
            x, y = _number(h["x_um"]), _number(h["y_um"])
        except (KeyError, TypeError, ValueError):
            raise FilmError(f"hole {hid!r} has no position in micrometres", [hid]) from None
        if not (math.isfinite(x) and math.isfinite(y)):
            raise FilmError(f"hole {hid!r} has a position that is not a number", [hid])
        # Two holes in one spot cannot both be laid: whatever the film is placed on, they land on the same
        # electrode and the placement is refused. Refusing the film here says so while it is being written,
        # rather than once at every run of a study that can never be run.
        same = [k.id for k in holes if math.hypot(k.x_um - x, k.y_um - y) <= TIE_UM]
        if same:
            raise FilmError(f"hole {hid!r} sits where {', '.join(same)} already sits; two holes cannot share "
                            "an electrode", [hid, *same])
        holes.append(Hole(hid, param, role, x, y))
    return Film(tuple(holes))


def _number(value: object) -> float:
    """A distance as a number, where True is not 1.

    Python counts a bool as an integer, so `float(True)` is 1.0 and a hole placed at `true` would be read
    as a hole one micrometre along -- a position nobody wrote, from a value that was never a measurement.
    """
    if isinstance(value, bool):
        raise ValueError("a distance is a number, not true or false")
    return float(value)


def placement_from_dict(data: object, film: Film) -> Placement:
    """Read a placement against the film it is for, so a moved hole that does not exist is a refusal."""
    # Nothing is not a placement either. A film with no placement was laid at the array's own origin, a
    # corner, so a submission that said where its holes are but not where the film sits ran on electrodes
    # nobody chose. `Placement()` is still the default of the type, for code that builds one itself.
    if data is None:
        raise FilmError("a film says where it sits; submit a placement with it")
    if not isinstance(data, dict):
        raise FilmError("a placement is an object")
    # `array` is this server's own answer, written with a run so that a rewired rig cannot change what the
    # run says it did. Sending a saved placement back is how a run is repeated, so it is read and ignored
    # rather than refused -- the electrodes are read from the device again either way.
    extra = sorted(set(data) - {"x_um", "y_um", "rotation_deg", "moved", "sites", "array"})
    if extra:
        raise FilmError(f"a placement names {', '.join(extra)}, which is not part of a placement")
    # A placement with no position is not a film laid at the origin: the origin is a corner of the array,
    # and a run admitted there would stimulate whatever happens to sit in that corner -- electrodes nobody
    # chose and nobody saw drawn. So where the film sits is asked for, and only the angle may be left out.
    missing = [k for k in ("x_um", "y_um") if data.get(k) is None]
    if missing:
        raise FilmError(f"a placement says where the film sits, and this one has no {', '.join(missing)}")
    try:
        x, y, turn = _number(data["x_um"]), _number(data["y_um"]), _number(data.get("rotation_deg") or 0.0)
    except (TypeError, ValueError):
        raise FilmError("a placement's position and angle are numbers") from None
    if not (math.isfinite(x) and math.isfinite(y) and math.isfinite(turn)):
        raise FilmError("a placement's position and angle are numbers")
    moved: dict[str, tuple[float, float]] = {}
    raw = data.get("moved") or {}
    if not isinstance(raw, dict):
        raise FilmError("the moved holes are an object keyed by hole id")
    known = {h.id for h in film.holes}
    for hid, step in raw.items():
        if hid not in known:
            raise FilmError(f"the placement moves {hid!r}, and the film has no such hole", [hid])
        if not isinstance(step, dict):
            raise FilmError(f"the step for {hid!r} is not an object", [hid])
        try:
            dx, dy = _number(step.get("dx_um") or 0.0), _number(step.get("dy_um") or 0.0)
        except (TypeError, ValueError):
            raise FilmError(f"the step for {hid!r} is not in micrometres", [hid]) from None
        if not (math.isfinite(dx) and math.isfinite(dy)):
            raise FilmError(f"the step for {hid!r} is not in micrometres", [hid])
        moved[hid] = (dx, dy)
    return Placement(x, y, turn, moved or None)


def at(hole: Hole, placement: Placement) -> tuple[float, float]:
    """Where a hole ends up: its own step first, then the film's turn, then the film's position.

    The angle is measured in the array's own coordinates, from the x axis towards the y axis, so a console
    that draws y downwards shows a positive angle turning the other way round and should say so in its own
    words rather than negate it here.
    """
    dx, dy = (placement.moved or {}).get(hole.id, (0.0, 0.0))
    x, y = hole.x_um + dx, hole.y_um + dy
    a = math.radians(placement.rotation_deg)
    cos, sin = math.cos(a), math.sin(a)
    return x * cos - y * sin + placement.x_um, x * sin + y * cos + placement.y_um


def place(film: Film, placement: Placement, electrodes: list[Electrode] | tuple[Electrode, ...]) -> list[Site]:
    """Match every hole to the electrode it sits on, or refuse.

    The nearest electrode wins, and where two are the same distance away the lower channel does, so the
    same film in the same place is matched the same way on every machine. Two holes on one electrode is a
    refusal: a film that asks to stimulate and to listen on one site is not a film anyone drew on purpose,
    and moving one of them to the next electrode along would be a different experiment nobody asked for.
    """
    if not electrodes:
        raise FilmError("this device does not say where its electrodes are, so a film cannot be placed on it")
    sites: list[Site] = []
    taken: dict[int, str] = {}
    clash: list[str] = []
    for hole in film.holes:
        hx, hy = at(hole, placement)
        best, best_d = None, math.inf
        for e in electrodes:
            d = math.hypot(e.x_um - hx, e.y_um - hy)
            if d < best_d - TIE_UM or (abs(d - best_d) <= TIE_UM and best is not None and e.channel < best.channel):
                best, best_d = e, d
                continue
            if d < best_d:                                    # nearer, but a tie: keep the lower channel
                best_d = min(best_d, d)
        assert best is not None
        if best.channel in taken:
            clash += [taken[best.channel], hole.id]
        taken[best.channel] = hole.id
        sites.append(Site(hole.id, best.channel, round(best_d, 3)))
    if clash:
        ordered = [h.id for h in film.holes if h.id in set(clash)]
        raise FilmError("two holes of this film land on one electrode; move the film or the holes apart", ordered)
    return sites


def fill(params: dict, film: Film, sites: list[Site], scalars: tuple[str, ...] | list[str] = ()) -> dict:
    """Put the matched channels into the template's parameters, in the film's own order.

    The order is the experiment: a template that reads its input channels in order gets a different run if
    they arrive in another one, so the holes decide and nothing is sorted on the way.

    `scalars` names the parameters that take one channel rather than a list -- a check that stimulates a
    single electrode has one -- so that a film of one hole can fill them too.
    """
    by_id = {s.id: s.channel for s in sites}
    out = dict(params)
    for param in film.params:
        got = [by_id[h.id] for h in film.holes if h.param == param]
        out[param] = got[0] if param in scalars else got
    return out


def differences(mine: list[Site], theirs: object) -> list[tuple[str, str]]:
    """Where somebody else's placement disagrees with this one, hole by hole.

    A client draws the film and works out the channels to show them; the server works them out again. This
    is the comparison, and it is about the channels rather than the distances, which a client may round
    differently without meaning anything by it. Each difference carries the hole it is about, so a screen
    can mark it on the picture; a difference about the shape of the placement itself carries no hole.
    """
    if theirs is None:
        return []
    if not isinstance(theirs, list):
        return [("", "the sites of a placement are a list")]
    got = {}
    for s in theirs:
        if not isinstance(s, dict) or not isinstance(s.get("id"), str):
            return [("", "every site of a placement names a hole")]
        got[s["id"]] = s.get("channel")
    out = []
    for site in mine:
        if site.id not in got:
            out.append((site.id, f"{site.id} is on channel {site.channel} here and is not in the placement"))
        elif got[site.id] != site.channel:
            out.append((site.id, f"{site.id} is on channel {site.channel} here and channel {got[site.id]} in the placement"))
    for hid in got:
        if all(s.id != hid for s in mine):
            out.append((hid, f"the placement has a hole {hid!r} that this film does not"))
    return out
