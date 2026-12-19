"""The safety envelope on its own: stack policies, see why a pulse is denied, verify the audit chain.

    python examples/03_safety_envelope.py

Uses only `cellenv-envelope` (standard library, no numpy), the same code that runs on the server and
inside every device agent. The numbers below are format examples, not validated safety limits.
"""
from cellenv_envelope import AuditLog, EnvelopeViolation, Guard, Policy, Pulse, verify_chain

lab = Policy(id="lab", version="2026-12", max_amplitude_ua=2.5, max_charge_per_run_nc=50.0,
             blocked_channels=frozenset({0, 7}), health_tiers=((0.0, 0.0), (0.5, 0.5), (0.8, 1.0)))
project = Policy(id="project-a", version="1", max_amplitude_ua=2.0, max_pulses_per_channel_per_s=5.0)

effective = lab.intersect(project)                 # strictest limit of each kind wins
print("effective:", effective.id, "max", effective.max_amplitude_ua, "uA", "digest", effective.digest[:12])
print("at health 0.6 the amplitude cap becomes", effective.scaled(0.6).max_amplitude_ua, "uA")

audit = AuditLog(key=b"lab-secret")                # HMAC-signed when a key is given
guard = Guard(effective, culture_id="C-001", health=1.0, audit=audit)

attempts = [
    (0.00, [27], Pulse(200, 1.5)),   # fine
    (0.05, [27], Pulse(200, 1.5)),   # same channel 50 ms later: over 5 pulses/s -> RATE
    (0.10, [7], Pulse(200, 1.0)),    # blocked channel -> CHANNELS
    (0.20, [28], Pulse(200, 2.4)),   # over the project's 2.0 uA -> AMPLITUDE
    (0.40, [28], Pulse(200, 1.0)),   # fine
]
for t, ch, pulse in attempts:
    try:
        guard.admit(t, ch, pulse)              # records the stim, or records the denial and raises
        verdict = "admit"
    except EnvelopeViolation as e:
        verdict = f"{e.decision.code}: {e.decision.reason}"
    print(f"t={t:.2f}s ch={ch} {pulse.amplitude_ua} uA -> {verdict}")

print("delivered charge:", round(guard.total_charge_nc, 3), "nC; denied:", guard.denied)
print("audit chain:", "intact" if verify_chain(audit.entries, b"lab-secret") is None else "BROKEN")

audit.entries[1]["amplitude_ua"] = 0.1             # tamper with history
bad = verify_chain(audit.entries, b"lab-secret")
print("after tampering: broken at seq", bad)
assert bad == 1
