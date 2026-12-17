from __future__ import annotations
from dataclasses import dataclass

# Reason codes are part of the public contract: gateways, agents and UIs switch on them.
CODES = ("OK", "CHANNELS", "AMPLITUDE", "WIDTH", "RATE", "RUN_BUDGET", "CULTURE_BUDGET", "HEALTH")


@dataclass(frozen=True)
class Decision:
    allowed: bool
    code: str
    reason: str = ""

    @classmethod
    def ok(cls) -> "Decision":
        return cls(True, "OK")

    @classmethod
    def deny(cls, code: str, reason: str) -> "Decision":
        assert code in CODES
        return cls(False, code, reason)


class EnvelopeViolation(ValueError):
    """Raised when a stimulation is denied. Carries the Decision."""

    def __init__(self, decision: Decision | str):
        if isinstance(decision, str):
            decision = Decision(False, "AMPLITUDE", decision)
        self.decision = decision
        super().__init__(f"{decision.code}: {decision.reason}")
