import hashlib
import json
import multiprocessing

import pytest

from cellenv_envelope import AuditLog, CultureStore, EnvelopeViolation, Guard, Policy, Pulse, key_id, unknown_key, verify_chain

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


def _spend_all(path, start, admitted):
    g = Guard(Policy(max_charge_per_culture_day_nc=10.0), "c", store=CultureStore(path))
    start.wait()
    n = 0
    for i in range(40):
        try:
            g.admit(i * 1.0, [1], P)               # 0.4 nC each: 25 fit in the day, for everyone together
            n += 1
        except EnvelopeViolation as e:
            assert e.decision.code == "CULTURE_BUDGET"
    admitted.put(n)


def test_culture_budget_holds_across_processes(tmp_path):
    ctx = multiprocessing.get_context("spawn")
    path, start, admitted = str(tmp_path / "c.jsonl"), ctx.Barrier(3), ctx.Queue()
    procs = [ctx.Process(target=_spend_all, args=(path, start, admitted)) for _ in range(3)]
    for p in procs:
        p.start()
    total = sum(admitted.get(timeout=60) for _ in procs)
    for p in procs:
        p.join(60)
        assert p.exitcode == 0
    assert total == 25
    assert len((tmp_path / "c.jsonl").read_text().splitlines()) == 25


def test_open_stores_see_each_others_charge(tmp_path):
    path = str(tmp_path / "c.jsonl")
    pol = Policy(max_charge_per_culture_day_nc=1.0)
    a, b = (Guard(pol, "c", store=CultureStore(path)) for _ in range(2))
    a.admit(0, [1, 2], P)                          # 0.8 nC, after b had opened the file
    with pytest.raises(EnvelopeViolation) as e:
        b.admit(0, [3], P)
    assert e.value.decision.code == "CULTURE_BUDGET"
    assert b.audit.entries[-1]["kind"] == "deny" and b.total_charge_nc == 0


def test_budget_spent_between_check_and_record_is_denied():
    class Contested(CultureStore):
        def spend(self, culture, wall_ts, charge_nc, cap_nc=None):
            self.add(culture, wall_ts, 1.0)        # someone else gets there after check() said yes
            return super().spend(culture, wall_ts, charge_nc, cap_nc)
    g = Guard(Policy(max_charge_per_culture_day_nc=1.0), "c", store=Contested())
    with pytest.raises(EnvelopeViolation) as e:
        g.admit(0, [1], P)
    assert e.value.decision.code == "CULTURE_BUDGET" and g.entries == [] and g.denied == 1


def test_store_survives_a_last_line_without_newline(tmp_path):
    path = tmp_path / "c.jsonl"
    CultureStore(str(path)).add("c", 0.0, 1.0)
    path.write_text(path.read_text().rstrip("\n"))
    CultureStore(str(path)).add("c", 0.0, 2.0)
    assert CultureStore(str(path)).charge_on("c", 0.0) == 3.0


def test_tiers_that_fall_as_health_rises_are_accepted_with_a_warning(tmp_path):
    # SPEC section 5: accepted, and an implementation may warn.
    body = {"id": "odd", "health_tiers": [[0.0, 1.0], [0.5, 0.2]]}
    assert "less healthy" in Policy.from_dict(body).warnings()[0]
    f = tmp_path / "p.json"
    f.write_text(json.dumps(body))
    with pytest.warns(UserWarning, match="less healthy"):
        Policy.load(str(f))
    assert Policy(health_tiers=((0.0, 0.0), (0.5, 0.5), (0.8, 1.0))).warnings() == []


def test_entries_missing_from_the_end_are_caught_with_the_head(tmp_path, capsys):
    from cellenv_envelope.cli import main
    g = Guard(Policy(), "c1")
    for i in range(3):
        g.admit(i * 1.0, [1], P)
    log, head = g.audit.entries, g.audit.head
    assert verify_chain(log, head=head) is None
    assert verify_chain(log[:-1]) is None          # what is left still links up
    assert verify_chain(log[:-1], head=head) == 3
    assert verify_chain([], head=head) == 0
    (tmp_path / "audit.jsonl").write_text("".join(json.dumps(e) + "\n" for e in log[:-1]))
    assert main(["verify", str(tmp_path / "audit.jsonl")]) == 0
    (tmp_path / "manifest.json").write_text(json.dumps({"safety": {"audit_head": head}}))
    assert main(["verify", str(tmp_path / "audit.jsonl")]) == 1
    assert "recorded head" in capsys.readouterr().out


# ---------- input the guard cannot reason about ----------

def test_a_clock_that_is_not_a_number_is_denied():
    g = Guard(Policy(max_pulses_per_channel_per_s=1))
    g.admit(0.0, [1], Pulse(200, 1.0))
    for t in (float("nan"), float("inf")):
        with pytest.raises(EnvelopeViolation, match="RATE"):
            g.admit(t, [1], Pulse(200, 1.0))
    with pytest.raises(EnvelopeViolation, match="RATE"):        # and it did not reset the channel's clock
        g.admit(0.5, [1], Pulse(200, 1.0))
    assert "NaN" not in g.audit.to_jsonl() and "Infinity" not in g.audit.to_jsonl()


def test_a_channel_twice_in_one_pulse_is_denied():
    with pytest.raises(EnvelopeViolation, match="RATE"):
        Guard(Policy()).admit(0.0, [5, 6, 5], Pulse(200, 1.0))


def test_a_fractional_channel_does_not_slip_past_a_block():
    g = Guard(Policy(blocked_channels=frozenset({5})))
    with pytest.raises(EnvelopeViolation, match="CHANNELS"):
        g.admit(0.0, [5.5], Pulse(200, 1.0))
    assert verify_chain(g.audit.entries) is None


@pytest.mark.parametrize("health", [50, -0.1, float("nan")])
def test_health_outside_the_score_is_refused(health):
    with pytest.raises(ValueError, match="between 0 and 1"):
        Guard(Policy(), health=health)


def test_a_late_delivery_moves_the_rate_limit():
    g = Guard(Policy(max_pulses_per_channel_per_s=10))
    g.stim_delivered(g.admit(0.0, [1], Pulse(200, 1.0)), 0.05)
    with pytest.raises(EnvelopeViolation, match="RATE"):
        g.admit(0.1, [1], Pulse(200, 1.0))
    g.admit(0.15, [1], Pulse(200, 1.0))
    assert (g.delivered, g.delivered_charge_nc) == (1, 0.4)


# ---------- the log on disk ----------

def test_an_entry_is_on_disk_before_append_returns(tmp_path):
    log = AuditLog(b"k", tmp_path / "audit.jsonl")
    for n in range(3):
        log.append({"kind": "x", "n": n})
        assert (tmp_path / "audit.jsonl").read_text() == log.to_jsonl()
    log.close()
    with pytest.raises(OSError):
        log.append({"kind": "x"})
    with pytest.raises(FileExistsError):                        # never onto another run's log
        AuditLog(path=tmp_path / "audit.jsonl")


def test_a_log_that_cannot_be_written_stops_stimulation(tmp_path):
    g = Guard(Policy(), audit=AuditLog(path=tmp_path / "audit.jsonl"))

    class Full:
        closed = False

        def write(self, _):
            raise OSError("no space left on device")
    real, g.audit._file = g.audit._file, Full()
    with pytest.raises(OSError):
        g.admit(0.0, [1], Pulse(200, 1.0))
    g.audit._file = real                                        # space again, but the file may hold half a line
    with pytest.raises(OSError):
        g.admit(1.0, [2], Pulse(200, 1.0))
    assert g.entries == []


def _log(*parts):
    """One log written with a different key (or none) for each part, as a process restarted with another key would."""
    entries = []
    for key, n in parts:
        a = AuditLog(key)
        a.entries = entries
        for _ in range(n):
            a.append({"kind": "note"})
    return [dict(e) for e in entries]


def test_a_replaced_key_still_checks_what_it_signed():
    log = _log((b"old", 2), (b"new", 2))
    assert verify_chain(log, [b"new", b"old"]) is None
    assert verify_chain(log, b"new") == 0 and unknown_key(log[0], b"new") == key_id(b"old")
    assert verify_chain(log, b"old") == 2 and unknown_key(log[0], b"old") is None
    swapped = [dict(e) for e in log]
    swapped[3]["sig"] = AuditLog(b"old").append({"kind": "note"})["sig"]
    assert verify_chain(swapped, [b"new", b"old"]) == 3


def test_a_log_signed_before_keys_had_names_still_verifies():
    from cellenv_envelope.audit import _canon, sign
    prev, log = "0" * 64, []
    for i in range(3):                               # as 0.2.0 wrote it
        body = {"seq": i, "prev": prev, "kind": "note"}
        prev = hashlib.sha256(_canon(body)).hexdigest()
        log.append({**body, "hash": prev, "sig": sign(b"old", prev)})
    assert verify_chain(log, b"old") is None and verify_chain(log, [b"new", b"old"]) is None
    assert verify_chain(log, b"new") == 0


def test_a_signature_cannot_be_taken_off_quietly():
    log = _log((b"k", 3))
    del log[1]["sig"]
    assert verify_chain(log) == 1                    # even without the key
    del log[1]["key_id"]
    assert verify_chain(log) == 1                    # and the name is part of what was hashed


def test_unsigned_entries_are_accepted_only_before_signing_began():
    log = _log((None, 2), (b"k", 2))
    assert verify_chain(log, b"k") == 0
    assert verify_chain(log, b"k", signed_from=2) is None
    assert verify_chain(_log((b"k", 2), (None, 1)), b"k") == 2


def test_verify_takes_several_keys_and_names_a_missing_one(tmp_path, capsys):
    from cellenv_envelope.cli import main
    f = tmp_path / "audit.jsonl"
    f.write_text("".join(json.dumps(e) + "\n" for e in _log((b"old", 1), (b"new", 1))))
    assert main(["verify", str(f), "--key", "new", "--key", "old"]) == 0
    assert main(["verify", str(f), "--key", "new"]) == 1
    assert key_id(b"old") in capsys.readouterr().out


def test_wait_s_says_how_long_until_the_rate_limit_allows_the_next_pulse():
    """A caller that would be denied with RATE can wait the gap out instead of tripping over it."""
    g = Guard(Policy(max_pulses_per_channel_per_s=10))      # one every 100 ms
    assert g.wait_s(0.0, [1]) == 0.0                        # nothing delivered yet, so nothing to wait for
    g.admit(0.0, [1], P)
    assert g.wait_s(0.0, [1]) == pytest.approx(0.1)
    assert g.wait_s(0.04, [1]) == pytest.approx(0.06)
    assert g.wait_s(0.04, [2]) == 0.0                       # another channel has its own clock
    assert g.wait_s(0.2, [1]) == 0.0                        # the gap has passed
    g.admit(0.15, [2], P)
    assert g.wait_s(0.2, [1, 2]) == pytest.approx(0.05)     # the longest wait of the channels asked about
    t = g.wait_s(0.04, [1])
    g.admit(0.04 + t, [1], P)                               # waiting that long is enough to be admitted


def test_wait_s_asks_for_no_wait_when_the_clock_makes_no_sense():
    g = Guard(Policy(max_pulses_per_channel_per_s=10))
    g.admit(0.0, [1], P)
    assert g.wait_s(float("nan"), [1]) == 0.0               # admit denies this with RATE; waiting cannot fix it
