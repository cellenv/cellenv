"""cellenv-envelope: safety envelopes for stimulating living neural cultures.

Four parts, each usable alone:
  Policy      a versioned, hashable limit spec; policies compose by intersection (strictest wins)
  Guard       checks every stimulation against a policy and admits or denies it, with a reason code
  CultureStore cumulative per-culture budgets that outlive a single job
  AuditLog    an append-only, hash-chained (optionally HMAC-signed) record of every admit and deny

and `report`, which explains a decision item by item for people (which limit, set by which layer).
"""
from .policy import Policy, Pulse, scale_for
from .decision import Decision, EnvelopeViolation
from .store import CultureStore
from .audit import AuditLog, verify_chain
from .guard import Guard
from .report import Layer, effective, stack, evaluate

__version__ = "0.1.0"
__all__ = ["Policy", "Pulse", "scale_for", "Decision", "EnvelopeViolation", "CultureStore",
           "AuditLog", "verify_chain", "Guard", "Layer", "effective", "stack", "evaluate"]
