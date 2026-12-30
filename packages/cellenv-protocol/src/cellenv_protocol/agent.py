"""Device agent runtime: runs next to one device, connects out to a gateway, runs what it is assigned.

Design rules:
  * The agent's own safety check is authoritative. It re-checks every assignment against its device
    limits intersected with the policy the gateway sent, and the Guard checks every pulse while running.
  * A run never depends on the connection. If the gateway goes away mid-run, the run finishes, the
    result is kept in the outbox on disk, and it is sent again after reconnecting. The gateway drops
    duplicates by run_id.
  * The agent stops stimulating by itself when the lease ends, without waiting for a cancel.
  * A run is never lost to a restart. If the agent dies mid-run, the next start closes that run from what it
    had written (FAILED, INTERRUPTED) and sends it like any other.
  * A run_id is run at most once. Assigned again, the agent offers the result it has.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import tarfile
import threading
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from numbers import Integral, Real
from pathlib import Path

from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

from cellenv import JobState, LocalRunner, RunInProgress, load_backend, provenance, recover_run, unfinished_runs
from cellenv.envelope import CultureStore, Policy
from cellenv.template import MAX_STOP_S
from cellenv.templates import REGISTRY
from cellenv.terms import CULTURE_FIELDS, describe_culture
from cellenv_envelope import key_id

from . import __version__
from .limits import default_limits
from .messages import PROTOCOL, SIGNED, ProtocolError, decode, encode, gateway_key_id, make, verify_message

log = logging.getLogger("cellenv.agent")

# How long the device has to describe itself at handshake before the agent connects without it.
DESCRIBE_TIMEOUT_S = 10.0


class _DeviceRead:
    """One read of the device at handshake, in a thread, so a reconnection can wait on it instead of
    starting a second one."""

    def __init__(self, agent: Agent):
        self._agent = agent
        self.answer: dict | None = None
        self.thread = threading.Thread(target=self._read, name="cellenv-describe-device", daemon=True)

    def start(self) -> None:
        self.thread.start()

    def _read(self) -> None:
        try:
            self.answer = self._agent._device_answer()
        except Exception:                    # reading this is a courtesy; failing it must not stop the agent
            log.warning("could not read the device's own description at handshake", exc_info=True)


def _wire(value):
    """One value of a device's own description, as the wire can carry it.

    An adapter built on arrays answers with `int64` and `str_`; `json.dumps` refuses the first outright, so
    a device whose firmware was a numpy integer never connected at all. Numbers come through as numbers,
    anything else as the text it prints as, and nothing as nothing.
    """
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, Integral):
        return int(value)
    if isinstance(value, Real):
        return float(value)
    if isinstance(value, (list, tuple)):
        return [_wire(v) for v in value]    # a firmware given as (1, 2) has to reach the gateway as [1, 2]
    listed = getattr(value, "tolist", None)
    if callable(listed):                    # and one given as array([1, 2]) the same way
        return _wire(listed())
    return str(value)


@dataclass
class AgentConfig:
    gateway: str                      # e.g. http://127.0.0.1:8700 (the lab server) or the hosted gateway URL
    token: str                        # device token, shown once when the device was registered
    backend: str = "sim"
    device_kind: str = "sim"
    device_options: dict = field(default_factory=dict)
    device_policy: Policy = field(default_factory=lambda: default_limits("sim"))
    work_dir: Path = Path("agent-data")
    audit_key: bytes | None = None
    gateway_keys: list[bytes] = field(default_factory=list)   # with any, only signed assignments are run
    reconnect_max_s: float = 30.0
    isolate: bool = True              # each template in a process of its own (cellenv.isolation)
    max_stop_s: float = MAX_STOP_S    # the longest a cancel, or a lease ending, may take to stop a run

    def __post_init__(self) -> None:
        """Refuse a gateway address this agent cannot finish a job with.

        The address is used twice: converted to ws:// for the control socket, and as given to upload the
        result package over HTTP. A `ws://` address passes the first use and fails the second, so the agent
        would connect, accept a job, stimulate a culture, and only then find it cannot deliver what it
        recorded. That is the wrong order to discover a typo in, so it is checked at startup instead.
        """
        scheme = urllib.parse.urlparse(self.gateway).scheme
        if scheme not in ("http", "https"):
            hint = f" (use http{'s' if scheme == 'wss' else ''}://...; the agent converts it for the socket)" \
                if scheme in ("ws", "wss") else ""
            raise ValueError(f"gateway must be an http or https address, got {self.gateway!r}{hint}")

    @property
    def ws_url(self) -> str:
        u = urllib.parse.urlparse(self.gateway)
        scheme = {"http": "ws", "https": "wss"}.get(u.scheme, u.scheme)
        return urllib.parse.urlunparse((scheme, u.netloc, u.path.rstrip("/") + "/agent/v1/connect", "", "", ""))


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class Agent:
    def __init__(self, cfg: AgentConfig):
        self.cfg = cfg
        self.backend = load_backend(cfg.backend)
        self.runs_dir = cfg.work_dir / "runs"
        self.outbox = cfg.work_dir / "outbox"
        for d in (self.runs_dir, self.outbox):
            d.mkdir(parents=True, exist_ok=True)
        self.store = CultureStore(str(cfg.work_dir / "culture-charge.jsonl"))
        self._ws = None
        self._welcomed = False                   # the gateway accepted the last hello
        self._send_lock = threading.Lock()
        self._stop = threading.Event()
        self._current: dict | None = None        # {"run_id", "cancel": Event, "lease_until"}
        self.device_id: str | None = None
        self._describing: _DeviceRead | None = None        # a handshake's read of the device, while it runs
        self.heartbeat_s = 5.0

    # ---------- connection ----------
    def send(self, msg: dict) -> bool:
        ws = self._ws
        if ws is None:
            return False
        try:
            with self._send_lock:
                ws.send(encode(msg))
            return True
        except (ConnectionClosed, OSError):
            return False

    def _device_answer(self) -> dict:
        """Open the device, read what it says about itself, and close it again."""
        from cellenv.backends import _open_from
        from cellenv.device import info_of, spec_of
        dev = _open_from(self.backend, dict(self.cfg.device_options))
        try:
            spec, info = spec_of(dev), info_of(dev)
        finally:
            dev.close()
        return {"layout": _wire(info.get("layout")), "firmware": _wire(info.get("firmware")),
                "adapter_version": _wire(info.get("adapter_version") or info.get("version")),
                "model": _wire(spec.model or info.get("model")),
                "channel_count": int(spec.channel_count or 0) or None,
                # Where the sites sit, so a console can draw the array the lab is actually wired to rather
                # than assume an 8x8 grid. An adapter that does not know leaves this out and is drawn as a
                # list of channel numbers; a lab's own array is drawn from these and from nothing else.
                "electrodes": [{"channel": e.channel, "x_um": e.x_um, "y_um": e.y_um} for e in spec.electrodes]
                              or None,
                "pitch_um": _wire(spec.pitch_um),
                "calls": list(spec.calls or []) or None,
                "round_trip_ms": _wire(spec.round_trip_ms), "settle_ms": _wire(spec.settle_ms),
                "measured": bool(spec.measured)}

    def describe_device(self, timeout_s: float = DESCRIBE_TIMEOUT_S) -> dict | None:
        """What the device says it is, read from the device itself at handshake.

        A validation record stands only while the device answers with the spec it was taken against, so the
        gateway has to hear the array, the firmware and the adapter's version each time an agent connects:
        an array rewired between two sessions is exactly the case the record is there to catch. The device is
        opened for this and closed again, and never while a run is on. An adapter that will not open, or
        says nothing, leaves this out rather than keeping the device offline: what is not known is not
        reported as a change.

        The read is given `timeout_s` and then given up on, in a thread of its own, because an adapter that
        takes a minute to open -- or never finishes -- would otherwise hold the handshake for that long and
        leave the device offline the whole time. A reconnection while a read is still going waits on that
        read instead of starting another: two reads would open the same device twice, which is the thing
        `await_device` exists to prevent. Each value is sent as a plain string or number: `int64` from an
        adapter built on arrays cannot be written to the wire, and that is not a reason for a device never
        to connect.
        """
        if self._current is not None:
            return None
        read = self._describing
        if read is None or not read.thread.is_alive():
            read = _DeviceRead(self)                     # the last one finished, so read the device again
            self._describing = read
            read.start()
        read.thread.join(timeout_s)
        if read.thread.is_alive():
            log.warning("the device did not describe itself within %ss; connecting without it", timeout_s)
            return None
        return read.answer

    def await_device(self, should_stop: Callable[[], object] | None = None, poll_s: float = 0.2) -> bool:
        """Wait for a handshake's read of the device to let go of it. False if it was given up on.

        The read opens the device, and the agent stops waiting for it after `DESCRIBE_TIMEOUT_S` so that a
        slow adapter does not keep the device offline. The read goes on, though, and it still holds the
        device: a run assigned in that window would open the same device a second time, which an adapter
        that allows one session at a time refuses outright, and one that allows two would have the read
        close the device under the run. So a run waits here for the read to finish first.

        The wait is not unconditional. `should_stop` is asked every `poll_s`, so a cancel or a lease that
        ends while an adapter is still opening is answered then and not whenever the adapter gets round to
        it -- and a read that never finishes cannot make the device unusable until the agent is restarted.
        """
        read = self._describing
        if read is None or not read.thread.is_alive():
            return True
        log.info("waiting for the device to finish describing itself before this run opens it")
        while read.thread.is_alive():
            if should_stop is not None and should_stop():
                return False
            read.thread.join(poll_s)
        return True

    def hello(self) -> dict:
        p = self.cfg.device_policy
        return make("hello", protocol=PROTOCOL, agent_version=__version__, backend=self.cfg.backend,
                    device=self.describe_device(),
                    device_kind=self.cfg.device_kind, channel_count=p.channel_count, limits=p.to_dict(),
                    templates={t.id: t.version for t in REGISTRY.values()},
                    environment=provenance.environment(full=False),
                    audit_key_id=key_id(self.cfg.audit_key) if self.cfg.audit_key else None,
                    # So that a gateway which cannot sign says so now, before a culture is stimulated for a run
                    # whose assignment this agent would refuse.
                    requires_signed=bool(self.cfg.gateway_keys),
                    gateway_key_ids=[gateway_key_id(k) for k in self.cfg.gateway_keys],
                    running=self._current["run_id"] if self._current else None)

    def recover(self) -> None:
        """Move every run an earlier process left behind into the outbox."""
        for out in unfinished_runs(self.runs_dir):
            try:
                m = recover_run(out)
                log.warning("run %s was cut off; reporting it as interrupted", m["job_id"])
            except RunInProgress:
                log.error("%s is still running in another process; two agents must not share a work folder", out)
            except Exception:                      # one damaged folder must not keep the device offline
                log.exception("cannot recover %s; it is left as it is", out)
        for manifest in self.runs_dir.glob("*/manifest.json"):     # finished, and not packed before the end
            self._to_outbox(manifest.parent)

    def run_forever(self) -> None:
        self.recover()
        delay = 1.0
        while not self._stop.is_set():
            try:
                headers = {"Authorization": f"Bearer {self.cfg.token}"}
                with connect(self.cfg.ws_url, additional_headers=headers, open_timeout=10) as ws:
                    self._ws = ws
                    self._welcomed = False
                    ws.send(encode(self.hello()))
                    self._session(ws)
            except (ConnectionClosed, OSError, TimeoutError) as e:
                log.warning("gateway connection lost: %s", e)
            except Exception as e:     # the handshake can fail with an HTTP status (bad token: 401)
                log.error("cannot connect to %s: %s", self.cfg.ws_url, e)
            finally:
                self._ws = None
            if self._welcomed:              # refused after connecting: go on slowing down
                delay, self._welcomed = 1.0, False
            if self._stop.wait(delay):
                break
            delay = min(delay * 2, self.cfg.reconnect_max_s)

    def stop(self) -> None:
        self._stop.set()
        if self._current:
            self._current["cancel"].set()
        ws = self._ws
        if ws is not None:
            ws.close()

    def _session(self, ws) -> None:
        hb = threading.Thread(target=self._heartbeats, args=(ws,), daemon=True)
        hb.start()
        self._flush_outbox()
        for raw in ws:
            try:
                msg = decode(raw, expect_from="gateway")
            except ProtocolError as e:
                log.error("bad message from gateway: %s", e)
                continue
            self._handle(msg)

    def _heartbeats(self, ws) -> None:
        while self._ws is ws and not self._stop.is_set():
            cur = self._current
            self.send(make("heartbeat", run_id=cur["run_id"] if cur else None,
                           state="running" if cur else "idle", outbox=len(list(self.outbox.glob("*.json")))))
            time.sleep(self.heartbeat_s)

    # ---------- messages ----------
    def _handle(self, msg: dict) -> None:
        t = msg["type"]
        if self.cfg.gateway_keys and t in SIGNED:
            try:
                verify_message(msg, self.cfg.gateway_keys)
            except ProtocolError as e:
                log.error("refused a message from the gateway: %s", e)
                if t == "assign":           # say why, so the run ends as refused instead of waiting for a lease
                    self.send(make("reject", run_id=msg["run_id"], code="SIGNATURE_INVALID", reason=str(e)))
                return
        if t == "welcome":
            self.device_id, self.heartbeat_s = msg["device_id"], float(msg["heartbeat_s"])
            self._welcomed = True
            if self.cfg.gateway_keys and msg.get("gateway_key_id") not in {gateway_key_id(k) for k in self.cfg.gateway_keys}:
                log.error("the gateway signs with key %s, which this agent does not hold: its assignments will be "
                          "refused. Give both sides the same key.", msg.get("gateway_key_id"))
            log.info("connected as %s", self.device_id)
        elif t == "assign":
            if self._current is not None and self._current["run_id"] == msg["run_id"]:
                self.send(make("ack", run_id=msg["run_id"]))       # the first ack was lost; it is already running
                return
            if self._current is not None:
                self.send(make("reject", run_id=msg["run_id"], code="BUSY", reason="agent is running another job"))
                return
            if self._has_result(msg["run_id"]):         # assigned again because our answer was lost on the way
                self._flush_outbox()
                return
            # Taken here and not in the thread, so a second assignment cannot slip in before it starts.
            self._current = {"run_id": msg["run_id"], "cancel": threading.Event(), "lease_until": float(msg["lease_until"])}
            threading.Thread(target=self._run, args=(msg,), daemon=True).start()
        elif t == "cancel":
            cur = self._current
            if cur and cur["run_id"] == msg["run_id"]:
                cur["cancel"].set()
        elif t == "upload":
            threading.Thread(target=self._upload, args=(msg,), daemon=True).start()
        elif t == "received":
            for p in self.outbox.glob(f"{msg['run_id']}.*"):
                p.unlink(missing_ok=True)
        elif t == "error":
            log.error("gateway: %s", msg["message"])

    def _cancelled(self, a: dict) -> bool:
        """Whether this assignment has been called off, or its lease has run out, before it started."""
        cur = self._current
        if cur is not None and cur["run_id"] == a["run_id"] and cur["cancel"].is_set():
            return True
        return time.time() > float(a["lease_until"])

    def _has_result(self, run_id: str) -> bool:
        return (self.outbox / f"{run_id}.json").exists()

    def _run(self, a: dict) -> None:
        try:
            out = self._execute(a)
        finally:
            self._current = None
        if out is not None:
            self._to_outbox(out)
            self._flush_outbox()

    @staticmethod
    def _culture_info(a: dict) -> dict | None:
        """What the gateway says is in the dish. It is there to be recorded, so one this agent cannot read is
        left out of the record and does not stop the run."""
        try:
            return describe_culture(**{k: v for k, v in (a.get("culture") or {}).items() if k in CULTURE_FIELDS})
        except (ValueError, AttributeError) as e:
            log.warning("run %s: culture description left out: %s", a["run_id"], e)
            return None

    def _execute(self, a: dict) -> Path | None:
        """Run an assignment and return its result folder, or None if it was refused."""
        run_id = a["run_id"]
        tpl = REGISTRY.get(a["template"])
        if tpl is None or tpl.version != a["version"]:
            have = tpl.version if tpl else None
            self.send(make("reject", run_id=run_id, code="TEMPLATE_MISMATCH",
                           reason=f"agent has {a['template']}@{have}, asked for @{a['version']}"))
            return None
        # A cancel or a lease that ends while the device is still being read is answered here, not after the
        # adapter finally opens: the run never started, so it is simply given back.
        if not self.await_device(lambda: self._cancelled(a)):
            expired = time.time() > float(a["lease_until"])
            self.send(make("reject", run_id=run_id, code="LEASE_EXPIRED" if expired else "CANCELLED",
                           reason=("the lease ended while the device was still describing itself" if expired
                                   else "stopped while the device was still describing itself")))
            return None
        try:
            policy = self.cfg.device_policy.intersect(Policy.from_dict(a["policy"]))
            runner = LocalRunner(self.backend, out_root=str(self.runs_dir), device_options=self.cfg.device_options,
                                 policy=policy, culture_id=a["culture_id"], health=float(a["health"]),
                                 store=self.store, audit_key=self.cfg.audit_key,
                                 isolate=self.cfg.isolate, culture_info=self._culture_info(a),
                                 max_stop_s=self.cfg.max_stop_s)
        except ValueError as e:
            self.send(make("reject", run_id=run_id, code="SPEC_INVALID", reason=f"policy: {e}"))
            return None
        job = runner.submit(tpl, **a["params"])
        job.id = run_id
        if job.state == JobState.REJECTED:                     # the agent's own check is final
            code, _, reason = (job.error or "").partition(": ")
            self.send(make("reject", run_id=run_id, code=code, reason=reason))
            return None
        runner.queue.clear()
        if self._current is None:
            self._current = {"run_id": run_id, "cancel": threading.Event(), "lease_until": float(a["lease_until"])}
        cancel = self._current["cancel"]
        self.send(make("ack", run_id=run_id))

        def should_stop():
            if cancel.is_set():
                return True
            if time.time() > float(a["lease_until"]):
                return "LEASE_EXPIRED: the lease ended before the run finished"
            return False
        runner.run_one(job, on_event=lambda e: self.send(make("progress", run_id=run_id, event=e)),
                       should_stop=should_stop)
        return Path(job.output_dir)

    # ---------- results ----------
    def _to_outbox(self, out: Path) -> None:
        """Pack a finished result folder. The record is written last and whole, and the folder goes only after
        it, so dying at any point here leaves something `recover` can pick up."""
        manifest = json.loads((out / "manifest.json").read_text())
        result = json.loads((out / "cellenv_result.json").read_text())
        run_id = manifest["job_id"]
        if not self._has_result(run_id):
            bundle = self.outbox / f"{run_id}.tar.gz"
            with tarfile.open(bundle, "w:gz") as tar:
                for p in sorted(out.iterdir()):
                    tar.add(p, arcname=p.name)
            record = {"run_id": run_id, **result, "manifest": manifest, "bytes": bundle.stat().st_size,
                      "sha256": _sha256(bundle), "uploaded": False}
            tmp = self.outbox / f"{run_id}.json.tmp"
            tmp.write_text(json.dumps(record))
            os.replace(tmp, self.outbox / f"{run_id}.json")
        shutil.rmtree(out, ignore_errors=True)

    def _flush_outbox(self) -> None:
        for p in sorted(self.outbox.glob("*.json")):
            rec = json.loads(p.read_text())
            if rec["uploaded"]:
                self._send_complete(rec)
            else:
                self.send(make("artifact_ready", run_id=rec["run_id"], bytes=rec["bytes"], sha256=rec["sha256"]))

    def _upload(self, msg: dict) -> None:
        run_id = msg["run_id"]
        meta = self.outbox / f"{run_id}.json"
        bundle = self.outbox / f"{run_id}.tar.gz"
        if not meta.exists():
            return
        url = urllib.parse.urljoin(self.cfg.gateway.rstrip("/") + "/", msg["url"].lstrip("/"))
        req = urllib.request.Request(url, data=bundle.read_bytes(), method="PUT", headers={
            "Authorization": f"Bearer {self.cfg.token}", "Content-Type": "application/gzip"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                r.read()
        except OSError as e:
            log.warning("upload of %s failed, will retry: %s", run_id, e)
            return
        rec = json.loads(meta.read_text())
        rec["uploaded"] = True
        meta.write_text(json.dumps(rec))
        self._send_complete(rec)

    def _send_complete(self, rec: dict) -> None:
        self.send(make("complete", run_id=rec["run_id"], state=rec["state"], error=rec["error"],
                       summary=rec["summary"], manifest=rec["manifest"]))

