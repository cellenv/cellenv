import json

import pytest

from cellenv_envelope import AuditLog, CultureStore, EnvelopeViolation, Guard, Policy, Pulse, verify_chain

P = Pulse(200, 1.0)   # 0.4 nC per channel


def test_stateless_codes():
    p = Policy(max_amplitude_ua=2.0, blocked_channels=frozenset({5}))
    assert p.check([1], P).allowed
    assert p.check([1], Pulse(200, 2.5)).code == "AMPLITUDE"
    assert p.check([1], Pulse(210, 1.0)).code == "WIDTH"
    assert p.check([5], P).code == "CHANNELS"
    assert p.check([], P).code == "CHANNELS"


def test_intersect_takes_strictest_and_is_reproducible():
    lab = Policy(id="lab", max_amplitude_ua=2.0, max_charge_per_culture_day_nc=100, blocked_channels=frozenset({0}),
                 health_tiers=((0.0, 0.0), (0.5, 1.0)))
    tpl = Policy(id="tpl", max_amplitude_ua=3.0, width_step_us=40, max_charge_per_run_nc=50, blocked_channels=frozenset({1}))
    p = lab.intersect(tpl)
    assert (p.max_amplitude_ua, p.width_step_us, p.max_charge_per_run_nc, p.max_charge_per_culture_day_nc) == (2.0, 40, 50, 100)
    assert p.blocked_channels == {0, 1}
    assert p.scaled(0.4).max_amplitude_ua == 0 and p.scaled(0.9).max_amplitude_ua == 2.0
    again = Policy.from_dict(json.loads(json.dumps(p.to_dict())))
    assert again.digest == p.digest


def test_unknown_field_or_spec_rejected():
    with pytest.raises(ValueError):
        Policy.from_dict({"spec": "cellenv-envelope/1", "max_amps": 3})
    with pytest.raises(ValueError):
        Policy.from_dict({"spec": "other/9"})


def test_guard_rate_and_run_budget():
    g = Guard(Policy(max_pulses_per_channel_per_s=10, max_charge_per_run_nc=1.0))
    g.admit(0.0, [1], P)
    with pytest.raises(EnvelopeViolation) as e:
        g.admit(0.05, [1], P)
    assert e.value.decision.code == "RATE"
    g.admit(0.2, [1, 2], Pulse(100, 1.0))          # 0.4 nC -> total 0.8
    with pytest.raises(EnvelopeViolation) as e:
        g.admit(0.5, [3], P)                       # would be 1.2 nC
    assert e.value.decision.code == "RUN_BUDGET"
    assert len(g.entries) == 2 and g.denied == 2


def test_culture_budget_spans_jobs_and_survives_restart(tmp_path):
    path = tmp_path / "cultures.jsonl"
    pol = Policy(max_charge_per_culture_day_nc=1.0)
    clock = lambda: 1_800_000_000.0
    g1 = Guard(pol, "culture-A", store=CultureStore(str(path)), clock=clock)
    g1.admit(0, [1, 2], P)                         # 0.8 nC used today
    g2 = Guard(pol, "culture-A", store=CultureStore(str(path)), clock=clock)   # new job, reloaded store
    with pytest.raises(EnvelopeViolation) as e:
        g2.admit(0, [3], P)
    assert e.value.decision.code == "CULTURE_BUDGET"
    g3 = Guard(pol, "culture-B", store=CultureStore(str(path)), clock=clock)   # other culture unaffected
    g3.admit(0, [3], P)
    g4 = Guard(pol, "culture-A", store=CultureStore(str(path)), clock=lambda: 1_800_086_400.0)  # next day
    g4.admit(0, [3], P)


def test_health_scaling_and_stop():
    pol = Policy(max_amplitude_ua=2.0, health_tiers=((0.0, 0.0), (0.5, 0.5), (0.8, 1.0)))
    assert Guard(pol, health=0.9).check(0, [1], Pulse(200, 2.0)).allowed
    assert Guard(pol, health=0.6).check(0, [1], Pulse(200, 2.0)).code == "AMPLITUDE"
    assert Guard(pol, health=0.6).check(0, [1], Pulse(200, 1.0)).allowed
    assert Guard(pol, health=0.3).check(0, [1], Pulse(200, 0.1)).code == "HEALTH"


def test_preflight_has_no_side_effects():
    g = Guard(Policy(max_charge_per_run_nc=1.0))
    plan = [(i * 1.0, [1], P) for i in range(3)]   # 1.2 nC total
    d = g.preflight(plan)
    assert not d.allowed and d.code == "RUN_BUDGET" and "step 2" in d.reason
    assert g.total_charge_nc == 0 and g.entries == []
    assert g.preflight(plan[:2]).allowed


def test_audit_chain_detects_tampering():
    key = b"agent-secret"
    g = Guard(Policy(), "c1", audit=AuditLog(key))
    for i in range(5):
        g.admit(i * 1.0, [1], P)
    with pytest.raises(EnvelopeViolation):
        g.admit(10.0, [1], Pulse(200, 9.0))
    log = [dict(e) for e in g.audit.entries]
    assert verify_chain(log, key) is None
    assert log[-1]["kind"] == "deny" and log[0]["policy"]["digest"] == Policy().digest
    log[3]["amplitude_ua"] = 0.5                   # someone edits a delivered stim
    assert verify_chain(log, key) == 3
    shortened = [dict(e) for e in g.audit.entries]
    del shortened[2]
    assert verify_chain(shortened, key) == 2
    assert verify_chain([dict(e) for e in g.audit.entries], b"wrong-key") == 0


def test_policy_written_before_the_rename_still_loads():
    from cellenv_envelope.policy import SPEC, Policy
    p = Policy.from_dict({"spec": "mosa-envelope/1"})
    assert p.to_dict()["spec"] == SPEC
    import pytest
    with pytest.raises(ValueError):
        Policy.from_dict({"spec": "other-envelope/1"})
