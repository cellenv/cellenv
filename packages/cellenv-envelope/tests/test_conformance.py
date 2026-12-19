"""The reference implementation must pass the suite that defines the format it implements.

If this fails, either the code drifted from spec/cellenv-envelope-1/SPEC.md or a case is wrong. Both are
worth stopping for: anyone writing a second implementation is working from that document and this suite.
"""
from cellenv_envelope.conformance import load, run


def test_every_conformance_case_passes():
    results = run()
    failed = [f"{r.kind} {r.name}: {r.detail}" for r in results if not r.ok]
    assert not failed, "\n".join(failed)
    assert len(results) >= 40


def test_the_suite_covers_every_case_kind():
    kinds = {c["kind"] for c in load()}
    assert kinds == {"policy_digest", "policy_reject", "intersect", "scaled", "check", "session",
                     "audit_verify"}


def test_every_case_has_a_name_and_says_what_it_is_for():
    for case in load():
        assert case["name"] and case["kind"], case
        assert case.get("about") or case["kind"] == "check", f"{case['name']} says nothing about itself"
