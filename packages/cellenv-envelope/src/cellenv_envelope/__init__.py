"""cellenv-envelope: safety envelopes for stimulating living neural cultures.

Four parts, each usable alone:
  Policy      a versioned, hashable limit spec; policies compose by intersection (strictest wins)
  Guard       checks every stimulation against a policy and admits or denies it, with a reason code
  CultureStore cumulative per-culture budgets that outlive a single job
  AuditLog    an append-only, hash-chained (optionally HMAC-signed) record of every admit and deny

and `report`, which explains a decision item by item for people (which limit, set by which layer).
"""
from .audit import AuditLog, chain_is_intact, key_id, unknown_key, verify_chain
from .decision import Decision, EnvelopeViolation
from .guard import Guard
from .policy import Policy, Pulse, scale_for
from .report import Layer, effective, evaluate, stack
from .store import CultureStore

__version__ = "0.4.0"
__all__ = [
           "AuditLog",
           "CultureStore",
           "Decision",
           "EnvelopeViolation",
           "Guard",
           "Layer",
           "Policy",
           "Pulse",
           "chain_is_intact",
           "effective",
           "evaluate",
           "key_id",
           "scale_for",
           "stack",
           "unknown_key",
           "verify_chain",
]
