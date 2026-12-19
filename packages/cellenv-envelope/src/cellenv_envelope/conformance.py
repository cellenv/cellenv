"""Run the cellenv-envelope/1 conformance suite against this implementation.

The cases are JSON, so the same suite checks an implementation in any language: port this runner, not the
cases. What each case means is in spec/cellenv-envelope-1/SPEC.md; this file only executes them.

The reference implementation is checked against the suite in its own test run, so the specification and the
code cannot drift apart without something going red.
"""
from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from .audit import AuditLog, verify_chain
from .decision import Decision, EnvelopeViolation
from .guard import Guard
from .policy import Policy, Pulse

# Installed packages have the suite beside the code; a checkout has it at the repository root.
_HERE = Path(__file__).resolve()
SUITE_DIRS = (_HERE.parent / "conformance",
              _HERE.parents[4] / "spec" / "cellenv-envelope-1" / "conformance")


def suite_dir() -> Path:
    for d in SUITE_DIRS:
        if d.is_dir():
            return d
    raise FileNotFoundError("conformance suite not found: " + ", ".join(str(d) for d in SUITE_DIRS))


@dataclass
class Result:
    name: str
    kind: str
    about: str
    ok: bool
    detail: str = ""


def _policy(d: dict) -> Policy:
    return Policy.from_dict(d)


def _pulse(d: dict) -> Pulse:
    return Pulse(width_us=d["width_us"], amplitude_ua=d["amplitude_ua"])


def _decision_as(d: Decision) -> dict:
    return {"allowed": d.allowed, "code": d.code}


def _policy_as(p: Policy) -> dict:
    return {**p.to_dict(), "digest": p.digest}


def _run_case(case: dict) -> tuple[bool, str]:
    kind = case["kind"]

    if kind == "policy_digest":
        got = _policy(case["policy"]).digest
        return got == case["digest"], f"digest {got}"

    if kind == "policy_reject":
        # A policy an implementation must refuse rather than read past: an unknown spec, or a field it
        # does not know, which would otherwise be a limit the lab believes is in force.
        try:
            _policy(case["policy"])
        except Exception:
            return True, "rejected"
        return False, "accepted a policy that must be rejected"

    if kind == "intersect":
        p = _policy(case["policies"][0])
        for other in case["policies"][1:]:
            p = p.intersect(_policy(other))
        return _subset(case["expect"], _policy_as(p))

    if kind == "scaled":
        return _subset(case["expect"], _policy_as(_policy(case["policy"]).scaled(case["health"])))

    if kind == "check":
        p = _policy(case["policy"])
        return _subset(case["expect"], _decision_as(p.check(case["channels"], _pulse(case["pulse"]))))

    if kind == "session":
        # A fixed clock: the daily culture budget is read against "now", and a case must not depend on
        # when it runs.
        now = float(case.get("now_s", 1_700_000_000.0))
        g = Guard(_policy(case["policy"]), culture_id=case.get("culture", "unassigned"),
                  health=case.get("health", 1.0), audit=AuditLog(), clock=lambda: now)
        got = []
        for step in case["steps"]:
            # Every step goes through admit, the way a caller uses it: a denial must refuse rather than
            # hand back something the caller can ignore, and it must leave a record.
            try:
                g.admit(step["t_s"], step["channels"], _pulse(step["pulse"]))
                got.append({"allowed": True, "code": "OK"})
            except EnvelopeViolation as exc:
                got.append({"allowed": False, "code": exc.decision.code})
        want = [{"allowed": s["allowed"], "code": s["code"]} for s in case["expect"]["steps"]]
        if got != want:
            return False, f"decisions {[s['code'] for s in got]}, expected {[s['code'] for s in want]}"
        if verify_chain(g.audit.entries) is not None:
            return False, "the guard's own audit chain does not verify"
        kinds = [e["kind"] for e in g.audit.entries]
        if "entry_kinds" in case["expect"] and kinds != case["expect"]["entry_kinds"]:
            return False, f"audit entries {kinds}, expected {case['expect']['entry_kinds']}"
        return True, f"{len(got)} steps, {len(g.audit.entries)} audit entries"

    if kind == "audit_verify":
        got = verify_chain(case["entries"], case["key"].encode() if case.get("key") else None)
        want = case["expect"]["bad_at"]
        return got == want, f"bad_at {got}"

    raise ValueError(f"unknown case kind {kind!r}")


def _subset(want: dict, got: dict) -> tuple[bool, str]:
    """A case states the fields it cares about; the rest of the result is free."""
    wrong = {k: (v, got.get(k)) for k, v in want.items() if got.get(k) != v}
    if wrong:
        return False, "; ".join(f"{k}: expected {w!r}, got {g!r}" for k, (w, g) in sorted(wrong.items()))
    return True, ", ".join(f"{k}={got.get(k)!r}" for k in sorted(want))


def load(directory: Path | None = None) -> Iterator[dict]:
    for path in sorted((directory or suite_dir()).glob("*.json")):
        doc = json.loads(path.read_text())
        for case in doc["cases"]:
            yield {"file": path.name, "about": doc.get("about", ""), **case}


def run(directory: Path | None = None) -> list[Result]:
    out = []
    for case in load(directory):
        try:
            ok, detail = _run_case(case)
        except Exception as exc:                      # a raise is a failure, with the reason
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        out.append(Result(case["name"], case["kind"], case.get("about", ""), ok, detail))
    return out
