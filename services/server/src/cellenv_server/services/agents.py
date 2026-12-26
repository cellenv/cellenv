"""Agent hub: the gateway side of the Cellenv agent protocol (proto/v1/messages.md).

Agents connect out to /agent/v1/connect with their device token. One connection per device; a new
connection from the same device replaces the old one. Messages from the scheduler thread are sent
through the app's event loop.
"""
from __future__ import annotations

import asyncio
import logging

from fastapi import WebSocket, WebSocketDisconnect

from cellenv_envelope import key_id
from cellenv_protocol import (
    LEGACY_PROTOCOLS,
    PROTOCOL,
    SIGNED,
    ProtocolError,
    decode,
    encode,
    gateway_key_id,
    make,
    sign_message,
)

from ..core.logging import log
from .audit import LabAudit
from .inventory import Inventory
from .jobs import Jobs

logger = logging.getLogger("cellenv.agents")


class AgentHub:
    def __init__(self, jobs: Jobs, inventory: Inventory, audit: LabAudit, heartbeat_s: float,
                 gateway_key: bytes | None = None):
        self.jobs, self.inv, self.audit, self.heartbeat_s = jobs, inventory, audit, heartbeat_s
        self.gateway_key = gateway_key
        self.loop: asyncio.AbstractEventLoop | None = None
        self._conns: dict[str, WebSocket] = {}
        jobs.send_to_agent = self.send

    def frame(self, msg: dict) -> str:
        """A message on the wire. What tells a device what to do to a culture is signed, so an agent given this
        gateway's key runs it and turns down anything else, whatever stands between the two."""
        return encode(sign_message(msg, self.gateway_key) if self.gateway_key and msg["type"] in SIGNED else msg)

    def send(self, device_id: str, msg: dict) -> bool:
        """Thread-safe: queue a message to a connected agent. False if the agent is not connected."""
        ws = self._conns.get(device_id)
        if ws is None or self.loop is None:
            return False
        asyncio.run_coroutine_threadsafe(self._send(device_id, ws, msg), self.loop)
        return True

    async def _send(self, device_id: str, ws: WebSocket, msg: dict) -> None:
        try:
            await ws.send_text(self.frame(msg))
        except Exception as e:                       # the next heartbeat timeout will notice
            log(logger, logging.WARNING, "send to agent failed", device=device_id, error=str(e))

    async def serve(self, ws: WebSocket) -> None:
        token = ws.headers.get("authorization", "").removeprefix("Bearer ")
        device = self.inv.device_by_token(token) if token else None
        if device is None or not device["enabled"]:
            await ws.close(code=4401, reason="unknown or disabled device token")
            return
        await ws.accept()
        did = device["id"]
        if (old := self._conns.get(did)) is not None:
            await old.close(code=4409, reason="replaced by a new connection")
        self._conns[did] = ws
        self.inv.connected.add(did)
        log(logger, logging.INFO, "agent connected", device=device["name"])
        try:
            while True:
                raw = await ws.receive_text()
                try:
                    msg = decode(raw, expect_from="agent")
                except ProtocolError as e:
                    await ws.send_text(encode(make("error", message=str(e))))
                    continue
                await self._handle(did, device["name"], ws, msg)
        except WebSocketDisconnect:
            pass
        finally:
            if self._conns.get(did) is ws:
                del self._conns[did]
                self.inv.connected.discard(did)
            log(logger, logging.INFO, "agent disconnected", device=device["name"])

    async def _handle(self, did: str, name: str, ws: WebSocket, msg: dict) -> None:
        t = msg["type"]
        self.inv.seen(did)
        if t == "hello":
            if msg["protocol"] != PROTOCOL and msg["protocol"] not in LEGACY_PROTOCOLS:
                await ws.send_text(encode(make("error", message=f"protocol {msg['protocol']} not supported, need {PROTOCOL}")))
                await ws.close(code=4400)
                return
            # Refused before it is given a run: with a key this server cannot check, every result would be turned down
            # after the culture had been stimulated for it.
            kid, keys = msg.get("audit_key_id"), self.audit.keys
            if kid and keys and kid not in {key_id(k) for k in keys}:
                log(logger, logging.ERROR, "agent refused: it signs with a key this server does not have", device=name, key=kid)
                await ws.send_text(encode(make("error", message=f"this agent signs its audit log with key {kid}, which the "
                                                                "server does not have: add it to CELLENV_AUDIT_VERIFY_KEYS there")))
                await ws.close(code=4403, reason="unknown audit key")
                return
            # Refused here for the same reason as an audit key it cannot check: an agent that runs signed
            # assignments only would turn every assignment down after the run had been set up for it.
            if msg.get("requires_signed") and not self.gateway_key:
                log(logger, logging.ERROR, "agent refused: it runs signed assignments only and this server has no "
                                           "gateway key", device=name)
                await ws.send_text(encode(make("error", message="this agent runs signed assignments only: set "
                                                                "CELLENV_GATEWAY_KEY on the server to the same key")))
                await ws.close(code=4403, reason="no gateway key")
                return
            self.inv.hello(did, msg)
            await ws.send_text(encode(make("welcome", device_id=did, heartbeat_s=self.heartbeat_s,
                                           **({"gateway_key_id": gateway_key_id(self.gateway_key)} if self.gateway_key else {}))))
            self.audit.append("device", "record", f"agent {name} connected ({msg['backend']}, agent {msg['agent_version']})")
            self.jobs.kick()
        elif t == "heartbeat":
            pass
        elif t == "ack":
            self.jobs.on_ack(msg["run_id"])
        elif t == "reject":
            self.jobs.on_reject(msg["run_id"], msg["code"], msg["reason"])
            self.jobs.kick()
        elif t == "progress":
            self.jobs.on_run_event(msg["run_id"], msg["event"])
        elif t == "artifact_ready":
            url = self.jobs.expect_bundle(msg["run_id"], msg["sha256"])
            await ws.send_text(self.frame(make("upload", run_id=msg["run_id"], url=url)))
        elif t == "complete":
            done = await asyncio.to_thread(self.jobs.on_complete, msg["run_id"], msg["state"], msg.get("error"),
                                           msg.get("summary"), msg["manifest"])
            if done:
                await ws.send_text(encode(make("received", run_id=msg["run_id"])))
            self.jobs.kick()
