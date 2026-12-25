"""Cellenv agent protocol v1 (see proto/v1/messages.md).

One WebSocket per device agent, opened by the agent (outbound only, so labs open no inbound port).
Every frame is a JSON object with a `type`. Gateways (the lab server, the hosted gateway) and agents
both use these helpers, so a message that one side sends is a message the other side accepts.
"""
from __future__ import annotations

import json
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
    # which names the key the agent signs with.
    "heartbeat":      ("agent", ("run_id", "state")),
    "ack":            ("agent", ("run_id",)),
    "reject":         ("agent", ("run_id", "code", "reason")),
    "progress":       ("agent", ("run_id", "event")),
    "artifact_ready": ("agent", ("run_id", "bytes", "sha256")),
    "complete":       ("agent", ("run_id", "state", "manifest")),
    # gateway -> agent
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


class ProtocolError(ValueError):
    pass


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
