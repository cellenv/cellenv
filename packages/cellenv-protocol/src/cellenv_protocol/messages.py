"""Cellenv agent protocol v1 (see proto/v1/messages.md).

One WebSocket per device agent, opened by the agent (outbound only, so labs open no inbound port).
Every frame is a JSON object with a `type`. Gateways (the lab server, the hosted gateway) and agents
both use these helpers, so a message that one side sends is a message the other side accepts.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import math
import time
from typing import Any

PROTOCOL = "cellenv-agent/1"
# Same messages, spoken by agents installed before the project was renamed. Accepted by the gateway.
LEGACY_PROTOCOLS = frozenset({"mosa-agent/1"})

# type -> (direction, required fields)
MESSAGES: dict[str, tuple[str, tuple[str, ...]]] = {
    # agent -> gateway
    "hello":          ("agent", ("protocol", "agent_version", "backend", "device_kind", "channel_count", "limits", "templates")),
    # `environment` is sent too (cellenv-environment/1, digest and versions, no component list over the
    # wire). Not required: an older agent that does not send it still connects. The same goes for `audit_key_id`,
    # which names the key the agent signs with, and for `requires_signed` with `gateway_key_ids`, which say that
    # this agent runs signed assignments only and which gateway keys it holds.
    "heartbeat":      ("agent", ("run_id", "state")),
    "ack":            ("agent", ("run_id",)),
    "reject":         ("agent", ("run_id", "code", "reason")),
    "progress":       ("agent", ("run_id", "event")),
    "artifact_ready": ("agent", ("run_id", "bytes", "sha256")),
    "complete":       ("agent", ("run_id", "state", "manifest")),
    # gateway -> agent
    # `gateway_key_id` is sent too when this gateway signs: the agent can say at once that it holds another key.
    "welcome":        ("gateway", ("device_id", "heartbeat_s")),
    "assign":         ("gateway", ("run_id", "job_id", "template", "version", "params", "culture_id", "health",
                                   "policy", "lease_until")),
    # `culture` (species, cell_line, cell_type) is sent too when the culture has a description. An older agent
    # ignores it.
    "upload":         ("gateway", ("run_id", "url")),
    "cancel":         ("gateway", ("run_id", "reason")),
    "received":       ("gateway", ("run_id",)),
    "error":          ("gateway", ("message",)),
}


# Gateway messages an agent must be able to trace back to its gateway: they decide what a device does to a
# culture, and where a result is sent. Signed when the two sides share a gateway key.
SIGNED = frozenset({"assign", "cancel", "upload"})
MAX_SIGNATURE_AGE_S = 300.0
"""How far a signed message's time may be from the receiver's, in either direction. It bounds what a recorded
message is good for: a run_id is used once, so a replayed assignment is turned down anyway, but a cancel is not
tied to anything of its own. Ahead as well as behind, so a message dated next week is not good all week, and so
that two clocks that disagree by more than this are noticed instead of trusted."""


class ProtocolError(ValueError):
    pass


def gateway_key_id(key: bytes) -> str:
    """A short name for a gateway key, worked out from the key itself, so that both sides can say which key
    they hold without sending it. It does not reveal a random key."""
    return hmac.new(key, b"cellenv-gateway-key-id", hashlib.sha256).hexdigest()[:12]


def _signed_bytes(msg: dict) -> bytes:
    """Everything in the message but the signature, in one canonical form both sides compute the same way.
    The form is defined in proto/v1/messages.md, and conformance/ holds examples of it."""
    return json.dumps({k: v for k, v in msg.items() if k != "sig"}, sort_keys=True, separators=(",", ":")).encode()


def sign_message(msg: dict, key: bytes, now: float | None = None) -> dict:
    """The same message with `issued_at`, `key_id` and `sig` on it. Both of the first two are signed with the
    rest, so neither can be changed without the signature falling apart."""
    body = {**msg, "issued_at": round(now if now is not None else time.time(), 3), "key_id": gateway_key_id(key)}
    return {**body, "sig": hmac.new(key, _signed_bytes(body), hashlib.sha256).hexdigest()}


def verify_message(msg: dict, keys: list[bytes], max_age_s: float = MAX_SIGNATURE_AGE_S, now: float | None = None) -> dict:
    """The message, if one of `keys` signed it and it is not too old. Raises ProtocolError otherwise.

    Several keys so that a gateway key can be replaced without stopping the devices: add the new one, let the
    gateway start signing with it, then take the old one off.
    """
    sig, kid = msg.get("sig"), msg.get("key_id")
    if not sig or not kid:
        raise ProtocolError(f"{msg['type']}: not signed, and this agent accepts signed messages only")
    # Anyone can put anything on the wire, so what a signature and a time are made of is checked before they are
    # used: hmac compares ASCII text only, and a time is a number. Neither may raise past this function.
    if not isinstance(sig, str) or not sig.isascii() or not isinstance(kid, str):
        raise ProtocolError(f"{msg['type']}: its signature is not a signature")
    body = _signed_bytes(msg)
    if not any(hmac.compare_digest(sig, hmac.new(k, body, hashlib.sha256).hexdigest()) for k in keys):
        held = ", ".join(sorted({gateway_key_id(k) for k in keys})) or "none"
        raise ProtocolError(f"{msg['type']}: signed with key {kid}, which is not a key this agent holds ({held})")
    try:
        issued_at = float(msg.get("issued_at") or 0)
        if not math.isfinite(issued_at):           # NaN compares false against any window, infinity overflows
            raise ValueError(issued_at)
    except (TypeError, ValueError, OverflowError):
        raise ProtocolError(f"{msg['type']}: signed at {msg.get('issued_at')!r}, which is not a time") from None
    off = (now if now is not None else time.time()) - issued_at
    if off > max_age_s:
        raise ProtocolError(f"{msg['type']}: signed {int(off)} s ago, older than the {int(max_age_s)} s this agent accepts")
    if -off > max_age_s:
        raise ProtocolError(f"{msg['type']}: signed {int(-off)} s from now; this agent and the gateway are more than "
                            f"{int(max_age_s)} s apart, or the message was made for later")
    return msg


def make(type_: str, **fields: Any) -> dict:
    if type_ not in MESSAGES:
        raise ProtocolError(f"unknown message type {type_!r}")
    missing = [f for f in MESSAGES[type_][1] if f not in fields]
    if missing:
        raise ProtocolError(f"{type_}: missing {missing}")
    return {"type": type_, **fields}


def encode(msg: dict) -> str:
    return json.dumps(msg, separators=(",", ":"))


def decode(raw: str | bytes, expect_from: str | None = None) -> dict:
    try:
        msg = json.loads(raw)
    except ValueError as e:
        raise ProtocolError(f"not JSON: {e}") from None
    if not isinstance(msg, dict) or msg.get("type") not in MESSAGES:
        raise ProtocolError(f"unknown message: {str(raw)[:80]}")
    direction, required = MESSAGES[msg["type"]]
    if expect_from is not None and direction != expect_from:
        raise ProtocolError(f"{msg['type']} is not sent by the {expect_from}")
    missing = [f for f in required if f not in msg]
    if missing:
        raise ProtocolError(f"{msg['type']}: missing {missing}")
    return msg
