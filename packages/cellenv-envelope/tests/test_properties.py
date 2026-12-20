"""Property-based tests: the envelope's invariants, checked against policies nobody would think to write.

The example tests say what happens for the cases we thought of. These say what must hold for every policy,
which is the part a safety argument rests on. Hypothesis generates the policies and the stimulation
schedules; each test states one invariant from spec/cellenv-envelope-1/SPEC.md.

Three defects came out of writing them, all now fixed in Policy.__post_init__:

  * a health tier scale above 1 multiplied max_amplitude_ua *upward*, so a policy file that read
    `max_amplitude_ua: 3.0` admitted 25 uA while the file an operator reviews still said 3
  * width_step_us of 0 reached the guard as ZeroDivisionError rather than a denial
  * max_pulses_per_channel_per_s of 0 did the same

An exception out of the guard is worse than a denial: whether the device fails closed then depends on
whoever catches it.
"""
from __future__ import annotations

import math
from dataclasses import replace

import pytest
from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from cellenv_envelope import (
    AuditLog,
    CultureStore,
    EnvelopeViolation,
    Guard,
    Policy,
    Pulse,
    chain_is_intact,
    scale_for,
)

# No max_examples here: how hard to look is the profile's call (tests/conftest.py), so that
# `make properties` actually runs more examples than `make test-py` rather than only claiming to.
LIMITS = dict(deadline=None, suppress_health_check=[HealthCheck.too_slow])

# Field ranges wide enough to be awkward, narrow enough to stay a policy a lab could write.
def _tiers(pairs):
    """Thresholds ascending with scales that do not fall as health rises.

    The format accepts any list, and a policy whose scale *falls* as a culture gets healthier is therefore
    valid while meaning the opposite of what health tiers are for. That is a sharp edge worth knowing about
    (it is noted in the specification), but it is not the policy class these properties are about.
    """
    by_threshold = dict(sorted({round(t, 3): round(sc, 3) for t, sc in pairs}.items()))
    out, floor = [], 0.0
    for t, sc in by_threshold.items():
        floor = max(floor, sc)
        out.append((t, floor))
    return tuple(out)


tiers = st.lists(st.tuples(st.floats(0, 1), st.floats(0, 1)), min_size=1, max_size=4).map(_tiers)

policies = st.builds(
    Policy,
    id=st.text(min_size=1, max_size=8),
    channel_count=st.integers(1, 64),
    max_amplitude_ua=st.floats(0.1, 20, allow_nan=False),
    max_width_us=st.integers(1, 2000),
    width_step_us=st.integers(1, 100),
    max_channels_per_stim=st.integers(1, 16),
    max_pulses_per_channel_per_s=st.floats(0.1, 200, allow_nan=False),
    max_charge_per_run_nc=st.floats(0, 1e6, allow_nan=False),
    max_charge_per_culture_day_nc=st.one_of(st.none(), st.floats(0, 1e7, allow_nan=False)),
    health_tiers=tiers,
)


@st.composite
def policy_with_channels(draw):
    """A policy whose blocked channels sit inside its own channel count, as a real one's would."""
    p = draw(policies)
    blocked = draw(st.frozensets(st.integers(0, p.channel_count - 1), max_size=8))
    return replace(p, blocked_channels=blocked)


pulses = st.builds(Pulse, width_us=st.integers(1, 2000),
                   amplitude_ua=st.floats(0.01, 50, allow_nan=False))
channel_lists = st.lists(st.integers(0, 80), min_size=0, max_size=20)


def limits_of(p: Policy) -> dict:
    """Everything that decides an outcome. `id` and `version` are provenance, not limits."""
    d = p.to_dict()
    d.pop("id"), d.pop("version")
    return d


# ---------------------------------------------------------------- intersection

@settings(**LIMITS)
@given(a=policy_with_channels(), b=policy_with_channels(), channels=channel_lists, pulse=pulses)
def test_intersection_is_never_more_permissive(a, b, channels, pulse):
    """The reason policies are stacked at all: the result can only be stricter than either input."""
    if a.intersect(b).check(channels, pulse).allowed:
        assert a.check(channels, pulse).allowed
        assert b.check(channels, pulse).allowed


@settings(**LIMITS)
@given(a=policy_with_channels(), b=policy_with_channels())
def test_intersection_does_not_depend_on_the_order_of_the_layers(a, b):
    """A lab policy and a device's limits stack to the same envelope either way round."""
    assert limits_of(a.intersect(b)) == limits_of(b.intersect(a))


@settings(**LIMITS)
@given(a=policy_with_channels(), b=policy_with_channels(), c=policy_with_channels())
def test_intersection_does_not_depend_on_how_the_layers_are_grouped(a, b, c):
    assert limits_of(a.intersect(b).intersect(c)) == limits_of(a.intersect(b.intersect(c)))


@settings(**LIMITS)
@given(p=policy_with_channels())
def test_a_policy_stacked_with_itself_keeps_its_own_limits(p):
    assert limits_of(p.intersect(p)) == limits_of(p)


# ---------------------------------------------------------------- health scaling

@settings(**LIMITS)
@given(p=policy_with_channels(), health=st.floats(0, 1))
def test_scaling_never_raises_a_ceiling(p, health):
    """This is the invariant whose absence was the first defect: `max_amplitude_ua` is a ceiling, and a
    health score can only lower it."""
    s = p.scaled(health)
    assert s.max_amplitude_ua <= p.max_amplitude_ua + 1e-9
    assert s.max_charge_per_run_nc <= p.max_charge_per_run_nc + 1e-9
    if p.max_charge_per_culture_day_nc is not None:
        assert s.max_charge_per_culture_day_nc <= p.max_charge_per_culture_day_nc + 1e-9
    # Widths, channels and rates belong to the hardware and the experiment, not to the culture (SPEC 5).
    assert (s.max_width_us, s.width_step_us, s.channel_count, s.max_channels_per_stim,
            s.max_pulses_per_channel_per_s) == (p.max_width_us, p.width_step_us, p.channel_count,
                                                p.max_channels_per_stim, p.max_pulses_per_channel_per_s)


@settings(**LIMITS)
@given(p=policy_with_channels(), lower=st.floats(0, 1), higher=st.floats(0, 1))
def test_a_healthier_culture_is_never_held_to_a_tighter_ceiling(p, lower, higher):
    assume(lower <= higher)
    assert p.scaled(lower).max_amplitude_ua <= p.scaled(higher).max_amplitude_ua + 1e-9


# ---------------------------------------------------------------- the digest

@settings(**LIMITS)
@given(p=policy_with_channels())
def test_a_policy_survives_a_round_trip_through_json_with_its_digest(p):
    """The digest is what an audit record names, so it has to mean the same thing after a file is written
    and read back."""
    again = Policy.from_dict(p.to_dict())
    assert again.digest == p.digest
    assert limits_of(again) == limits_of(p)


@settings(**LIMITS)
@given(a=policy_with_channels(), b=policy_with_channels())
def test_policies_with_different_limits_have_different_digests(a, b):
    assume(limits_of(a) != limits_of(b) or (a.id, a.version) != (b.id, b.version))
    assert a.digest != b.digest


# ---------------------------------------------------------------- the guard

schedules = st.lists(st.tuples(st.floats(0, 60, allow_nan=False),
                               st.lists(st.integers(0, 80), min_size=0, max_size=6),
                               pulses), max_size=25)


def _run(policy, health, schedule, store=None):
    g = Guard(policy, "culture", health=health, store=store or CultureStore(), audit=AuditLog(),
              clock=lambda: 1_700_000_000.0)
    admitted = []
    for t, ch, pulse in schedule:
        try:
            g.admit(t, ch, pulse)
            admitted.append((t, ch, pulse))
        except EnvelopeViolation:
            pass
    return g, admitted


@settings(**LIMITS)
@given(p=policy_with_channels(), health=st.floats(0, 1), schedule=schedules)
def test_the_guard_never_admits_anything_the_policy_forbids(p, health, schedule):
    """Whatever the schedule, every pulse that got through satisfies the scaled policy, and the run budget
    holds at the end."""
    g, admitted = _run(p, health, schedule)
    eff = p.scaled(health)
    for _t, ch, pulse in admitted:
        assert eff.check(ch, pulse).allowed
        assert 0 < pulse.amplitude_ua <= eff.max_amplitude_ua + 1e-12
        assert pulse.width_us % eff.width_step_us == 0
        assert 1 <= len(ch) <= eff.max_channels_per_stim
        assert all(0 <= c < eff.channel_count and c not in eff.blocked_channels for c in ch)
    assert g.total_charge_nc <= eff.max_charge_per_run_nc + 1e-6


@settings(**LIMITS)
@given(p=policy_with_channels(), health=st.floats(0.01, 1), schedule=schedules)
def test_a_channel_is_never_stimulated_faster_than_its_rate_limit(p, health, schedule):
    g, _ = _run(p, health, schedule)
    gap = 1.0 / p.scaled(health).max_pulses_per_channel_per_s
    last: dict[int, float] = {}
    for e in g.entries:
        for c in e["channels"]:
            if c in last:
                assert e["t_s"] - last[c] >= gap - 1e-6, f"channel {c} again after {e['t_s'] - last[c]}s"
            last[c] = e["t_s"]


@settings(**LIMITS)
@given(p=policy_with_channels(), health=st.floats(0, 1), schedule=schedules)
def test_checking_a_stimulation_changes_nothing(p, health, schedule):
    """`check` is what a gateway calls to answer a question. Asking must not spend any budget."""
    g, _ = _run(p, health, schedule)
    before = (g.total_charge_nc, len(g.audit.entries), dict(g._last_stim_s))
    for t, ch, pulse in schedule:
        first = g.check(t, ch, pulse)
        assert (first.allowed, first.code) == (g.check(t, ch, pulse).allowed, g.check(t, ch, pulse).code)
    assert (g.total_charge_nc, len(g.audit.entries), dict(g._last_stim_s)) == before


@settings(**LIMITS)
@given(p=policy_with_channels(), health=st.floats(0, 1), schedule=schedules)
def test_preflight_agrees_with_what_the_run_does(p, health, schedule):
    """A plan that preflight passes must run to completion, and one it rejects must fail at the step it
    named. This is the whole value of a dry run: a lab is told before the culture is touched."""
    store = CultureStore()
    g = Guard(p, "culture", health=health, store=store, audit=AuditLog(),
              clock=lambda: 1_700_000_000.0)
    verdict = g.preflight(schedule)
    _, admitted = _run(p, health, schedule, store=store.snapshot())
    if verdict.allowed:
        assert len(admitted) == len(schedule), "preflight passed a schedule the run then denied"
    else:
        assert len(admitted) < len(schedule)


@settings(**LIMITS)
@given(p=policy_with_channels(), health=st.floats(0, 1), schedule=schedules)
def test_preflight_spends_nothing(p, health, schedule):
    store = CultureStore()
    g = Guard(p, "culture", health=health, store=store, audit=AuditLog(),
              clock=lambda: 1_700_000_000.0)
    g.preflight(schedule)
    assert g.total_charge_nc == 0.0
    assert store.charge_on("culture", 1_700_000_000.0) == 0.0


# ---------------------------------------------------------------- the audit log

@settings(**LIMITS)
@given(p=policy_with_channels(), health=st.floats(0, 1), schedule=schedules)
def test_the_audit_chain_verifies_and_records_every_decision(p, health, schedule):
    g, admitted = _run(p, health, schedule)
    assert chain_is_intact(g.audit.entries)
    kinds = [e["kind"] for e in g.audit.entries]
    assert kinds[0] == "open"
    assert kinds.count("stim") == len(admitted)
    assert kinds.count("deny") == len(schedule) - len(admitted) == g.denied


@settings(deadline=None,
          suppress_health_check=[HealthCheck.too_slow, HealthCheck.filter_too_much])
@given(p=policy_with_channels(), n=st.integers(1, 8),
       field=st.sampled_from(["amplitude_ua", "width_us", "charge_nc", "t_s", "channels"]),
       i=st.integers(0, 40))
def test_changing_any_recorded_stimulation_breaks_the_chain(p, n, field, i):
    """An audit log is only worth keeping if an edit to it is detectable.

    The schedule is built from the policy rather than drawn freely: a random schedule is almost always
    denied outright, which leaves no delivered stimulation to tamper with.
    """
    allowed = sorted(set(range(p.channel_count)) - set(p.blocked_channels))[:p.max_channels_per_stim]
    assume(allowed and p.max_amplitude_ua > 0 and p.width_step_us <= p.max_width_us)
    pulse = Pulse(p.width_step_us, p.max_amplitude_ua)
    assume(pulse.charge_nc * len(allowed) * n <= p.max_charge_per_run_nc)
    gap = 1.0 / p.max_pulses_per_channel_per_s
    schedule = [(k * gap * 1.5, allowed, pulse) for k in range(n)]
    g, _ = _run(p, 1.0, schedule)
    stims = [e for e in g.audit.entries if e["kind"] == "stim" and field in e]
    assume(stims)
    target = stims[i % len(stims)]
    edited = [dict(e) for e in g.audit.entries]
    for e in edited:
        if e.get("seq") == target.get("seq"):
            e[field] = (e[field] + [99]) if field == "channels" else ((e[field] or 0) + 1)
    assert not chain_is_intact(edited)


# ---------------------------------------------------------------- malformed policies

@settings(**LIMITS)
@given(
    channel_count=st.integers(-50, 128),
    width_step_us=st.integers(-10, 200),
    rate=st.floats(-5, 500, allow_nan=False),
    scale=st.floats(-2, 5, allow_nan=False),
    amplitude=st.floats(-5, 50, allow_nan=False),
)
def test_a_policy_is_either_refused_or_enforceable(channel_count, width_step_us, rate, scale, amplitude):
    """A policy file is operator input. Either it is refused with a reason, or every call on it answers --
    never an exception out of the guard, because what happens then is up to whoever catches it.
    """
    raw = {"channel_count": channel_count, "width_step_us": width_step_us,
           "max_pulses_per_channel_per_s": rate, "max_amplitude_ua": amplitude,
           "health_tiers": [[0.0, scale]]}
    try:
        p = Policy.from_dict(raw)
    except ValueError:
        return
    g = Guard(p, "culture", health=0.9, audit=AuditLog(), clock=lambda: 1_700_000_000.0)
    d = g.check(0.0, [0], Pulse(20, 1.0))
    assert d.code in ("OK", "CHANNELS", "AMPLITUDE", "WIDTH", "RATE", "RUN_BUDGET", "CULTURE_BUDGET",
                      "HEALTH")
    assert math.isfinite(p.scaled(0.9).max_amplitude_ua)
    assert p.scaled(0.9).max_amplitude_ua <= p.max_amplitude_ua + 1e-9


def test_the_scale_that_would_raise_a_ceiling_is_refused():
    """The first defect these properties found, kept as a case so it cannot come back."""
    with pytest.raises(ValueError, match="scale"):
        Policy.from_dict({"max_amplitude_ua": 3.0, "health_tiers": [[0.0, 10.0]]})


@pytest.mark.parametrize("raw", [{"width_step_us": 0}, {"max_pulses_per_channel_per_s": 0.0}])
def test_the_policies_that_used_to_crash_the_guard_are_refused(raw):
    with pytest.raises(ValueError):
        Policy.from_dict(raw)


def test_scale_for_outside_every_tier_is_zero():
    assert scale_for(((0.5, 1.0),), 0.4) == 0.0
    assert scale_for(((0.5, 1.0),), 0.5) == 1.0
