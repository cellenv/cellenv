"""Run a template in a process of its own, away from the device, the guard and the audit log.

In one process, a template that sets out to get around the guard can: it can find the device object, or replace
`Guard.check`. Here the template's process holds neither. It can ask for a pulse over a pipe, and this process
decides with the same `RunContext`, guard and audit log as any other run. A template that hangs or crashes
takes only its own process with it, and a cancel or a lease ending stops it even while it computes.

The process is also kept small: it starts in a scratch folder of its own, with limits on memory, open files
and core dumps (as far as the system sets them; `unsupported_limits` says), and what it writes to stderr is kept
and quoted if it crashes instead of going to the lab's log.

What this does not do: the template's process runs as the same operating-system user. It can still open files
that user can, reach the network, or open a device that any program of that user can open. Against code written
to attack the machine, give the agent a user or container of its own and keep the device reachable from there
only. The limits here are POSIX (`resource`); on Windows there are none, and `Limits.enforced` says so."""
from __future__ import annotations

import contextlib
import json
import logging
import os
import queue
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from functools import cache
from pathlib import Path

from .device import _plain_value as _plain
from .envelope import EnvelopeViolation, Policy, Pulse
from .template import Cancelled, RunContext, Template, TemplateConfig

POLL_S = 0.1                        # how often a silent template is checked against a cancel or its lease
START_TIMEOUT_S = 60.0              # to import a file and describe it, or check parameters
_MAX_LINE = 32 * 1024 * 1024
_STDERR_KEPT = 4000                 # characters of the template's stderr quoted when it crashes


@dataclass(frozen=True)
class Limits:
    """What one template's process may use. Applied by the process on itself, before the template is loaded, as
    hard limits, so the template cannot raise them again.

    They are a bound on a mistake, not a defence against an attacker: a template that takes more than this ends
    with its own run and leaves the machine, the gateway and the other runs as they were. None means no limit.
    """
    memory_mb: int | None = 4096          # address space: a runaway allocation ends this run, not the machine
    open_files: int | None = 256          # a template reads its inputs and writes its outputs, not thousands
    file_size_mb: int | None = 8192       # one enormous file fills the disk the results are kept on
    cpu_s: float | None = None            # off by default: a cancel and the lease already bound a run in time
    processes: int | None = None          # off by default: a template may use a tool of its own
    core_dumps: bool = False              # a crash of a process holding experiment data writes no image of it

    @property
    def enforced(self) -> bool:
        """False where the operating system offers none of this (Windows), so a caller can say so.

        True does not promise every one of them: macOS will not cap address space, and the limit on the heap tried
        in its place was refused as well on the macOS this was checked on, so no memory limit applies there. What
        a run's process could not set is in the lab's log, and `unset` on the process that ran it."""
        return os.name == "posix"


log = logging.getLogger("cellenv.isolation")


class TemplateError(RuntimeError):
    """The template failed in its own process. The text is what the run records."""


class TemplateParamsError(ValueError):
    """Parameters the template's schema refuses, found in its own process. `errors()` as pydantic gives them."""

    def __init__(self, text: str, errors: list[dict]):
        super().__init__(text)
        self._errors = errors

    def errors(self) -> list[dict]:
        return self._errors


@cache
def unsupported_limits(limits: Limits = Limits()) -> frozenset[str]:
    """Which of these limits this system will not set, by asking a process of its own to try them.

    A lab can print this to see what isolation bounds here and what it leaves to the machine. Asked once per set
    of limits; the answer does not change while the machine is up.
    """
    code = ("import json, sys; from cellenv._template_host import apply_limits;"
            " print(json.dumps(apply_limits(json.loads(sys.argv[1]))))")
    try:
        out = subprocess.run([sys.executable, "-P", "-c", code, json.dumps(asdict(limits))],
                             capture_output=True, text=True, timeout=START_TIMEOUT_S, check=True)
        return frozenset(json.loads(out.stdout))
    except (OSError, ValueError, subprocess.SubprocessError):
        return frozenset()                  # it could not be asked; the run itself says what it could not set


class _Process:
    """The child and its pipe. Reading and writing are on threads of their own, so a child that stops answering,
    or stops listening, cannot hold up the checks on this side."""

    def __init__(self, task: dict, limits: Limits | None = None):
        # Secrets of this process (the audit key, a device token) are none of the template's business.
        env = {k: v for k, v in os.environ.items() if not k.startswith("CELLENV_")}
        own_group = ({"start_new_session": True} if os.name == "posix"
                     else {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP})
        # A folder of its own: what a template writes without saying where lands here and goes with the process,
        # not in the run's result folder or wherever the lab server happens to have been started.
        self.scratch = Path(tempfile.mkdtemp(prefix="cellenv-template-"))
        self._err = open(self.scratch / "stderr.log", "w+b")    # kept, so a crash can say what the template printed  # noqa: SIM115
        # -P: the current directory is not searched for modules unless the caller's own path has it.
        self.p = subprocess.Popen([sys.executable, "-P", "-m", "cellenv._template_host"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=self._err, cwd=self.scratch, env=env, **own_group)
        self.unset: list[str] = []                             # limits this system would not set, as it said
        self._in: queue.Queue = queue.Queue(maxsize=16)
        self._out: queue.Queue = queue.Queue(maxsize=1)
        self._closing = threading.Event()
        self._tick_at = time.monotonic() + POLL_S
        for fn in (self._read, self._write):
            threading.Thread(target=fn, name="cellenv-template-pipe", daemon=True).start()
        # Absolute: the child starts in its own folder, so a relative entry would point somewhere else there.
        self.send({"path": [os.path.abspath(p) for p in sys.path if p], "limits": asdict(limits or Limits()), **task})

    def _read(self) -> None:
        line = b""
        with contextlib.suppress(OSError, ValueError):
            while (line := self.p.stdout.readline(_MAX_LINE)).endswith(b"\n"):
                if not self._offer(line):
                    return
        self._offer(b"")

    def _offer(self, line: bytes) -> bool:
        while not self._closing.is_set():
            with contextlib.suppress(queue.Full):
                self._in.put(line, timeout=POLL_S)
                return True
        return False

    def _write(self) -> None:
        with contextlib.suppress(OSError, ValueError):
            while (data := self._out.get()) is not None:
                self.p.stdin.write(data)
                self.p.stdin.flush()

    def _wait(self, step: Callable, tick: Callable[[], None] | None):
        """Do a queue operation, calling `tick` every POLL_S. `tick` raises to give up."""
        while True:
            if tick is not None and time.monotonic() >= self._tick_at:
                tick()
                self._tick_at = time.monotonic() + POLL_S
            try:
                return step()
            except (queue.Empty, queue.Full):
                pass

    def send(self, msg: dict, tick=None) -> None:
        # The same conversion the result package uses: a numpy number crosses as a number and an array as
        # the list it already is, so an adapter built on arrays can be run in a process of its own too.
        data = json.dumps(msg, separators=(",", ":"), default=_plain).encode() + b"\n"
        self._wait(lambda: self._out.put(data, timeout=POLL_S), tick)

    def receive(self, tick=None) -> dict:
        while True:
            line = self._wait(lambda: self._in.get(timeout=POLL_S), tick)
            if not line:
                raise TemplateError(f"TEMPLATE_CRASHED: {self._ended()} before the template returned")
            try:
                msg = json.loads(line)
                msg["op"]
            except (ValueError, TypeError, KeyError):
                raise TemplateError("TEMPLATE_CRASHED: the template's process sent something that is not a request") from None
            if msg["op"] != "limits":          # said once, before the template is loaded; not the caller's business
                return msg
            self.unset = list(msg.get("unset") or [])
            if self.unset:
                log.warning("the template's process could not limit %s on this system; a template that takes more "
                            "than that is bounded by the machine, not by cellenv", ", ".join(self.unset))

    def _ended(self) -> str:
        try:
            code = self.p.wait(2)
        except subprocess.TimeoutExpired:
            return "its process closed the pipe" + self.stderr_tail()
        if code < 0:
            with contextlib.suppress(ValueError):
                return f"its process was ended by {signal.Signals(-code).name}" + self.stderr_tail()
        return f"its process exited with code {code}" + self.stderr_tail()

    def stderr_tail(self) -> str:
        """The end of what the template printed to stderr, to say with a crash. A template that printed nothing
        adds nothing."""
        try:
            self._err.flush()
            size = self._err.tell()
            self._err.seek(max(0, size - _STDERR_KEPT * 4))
            text = self._err.read().decode("utf-8", "replace").strip()
        except (OSError, ValueError):
            return ""
        return f"; it printed: {text[-_STDERR_KEPT:]}" if text else ""

    def close(self, finished: bool) -> None:
        """End the process, and any it started. One that has returned its result gets a moment to exit by itself."""
        if finished:
            with contextlib.suppress(subprocess.TimeoutExpired):
                self.p.wait(2)
        self._closing.set()
        if os.name == "posix":
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(self.p.pid, signal.SIGKILL)
        with contextlib.suppress(OSError):
            self.p.kill()
        self.p.wait()
        with contextlib.suppress(queue.Full):
            self._out.put_nowait(None)
        with contextlib.suppress(OSError, ValueError):
            self.p.stdin.close()
        with contextlib.suppress(OSError, ValueError):
            self._err.close()
        shutil.rmtree(self.scratch, ignore_errors=True)


def _ask(task: dict, limits: Limits | None = None) -> object:
    """Start a process for one question that needs no device."""
    until = time.monotonic() + START_TIMEOUT_S

    def tick() -> None:
        if time.monotonic() > until:
            raise TemplateError(f"the template's process gave no answer in {START_TIMEOUT_S:.0f} s")
    child, done = _Process(task, limits), False
    try:
        msg = child.receive(tick)
        done = True
    finally:
        child.close(done)
    if msg["op"] != "done":
        raise TemplateError(str(msg.get("error")))
    return msg["result"]


def target_of(template: type[Template]) -> dict:
    """How another process finds this template. Raises ValueError if it cannot."""
    if (target := getattr(template, "isolated_target", None)) is not None:
        return target
    module, name = template.__module__, template.__qualname__
    if module == "__main__" or "<locals>" in name:
        raise ValueError(f"template {template.id!r} cannot run in its own process: it is defined in "
                         f"{'the main script' if module == '__main__' else 'a function'}; put it in a module or a file")
    if module.startswith("cellenv_user_templates."):
        return {"file": sys.modules[module].__file__, "id": template.id}
    return {"module": module, "name": name}


# ---------- running ----------

def run_isolated(template: type[Template], params: dict, ctx: RunContext, limits: Limits | None = None) -> dict:
    """`template().run(ctx)`, with the template in its own process. Same result, same events, same audit log.

    A denied pulse and a device error are raised in the template, as in one process. A cancel is not passed on:
    the template's process is ended."""
    device = ctx.device
    child = _Process({"do": "run", "target": target_of(template), "params": params,
                      "expect": [template.id, template.version],
                      "device": {"channel_count": int(device.channel_count), "is_simulated": bool(device.is_simulated)},
                      "policy": ctx.ledger.policy.to_dict()},
                     limits)
    done, raised = False, None
    try:
        while True:
            msg = child.receive(ctx._check_stop)
            op = msg["op"]
            if op == "done":
                done = True
                return msg["result"]
            if op == "error":
                if msg.get("passed_on") and raised is not None:
                    raise raised
                raise TemplateError(str(msg.get("error")) + child.stderr_tail())
            if op == "emit":
                ctx.emit(msg["kind"], **msg["data"])
                continue
            if op not in _CALLS:
                raise TemplateError(f"TEMPLATE_CRASHED: the template's process asked for {op!r}")
            ctx._check_stop()
            try:
                reply = {"ok": _CALLS[op](ctx, msg)}
            except Cancelled:
                raise
            except EnvelopeViolation as e:
                raised, reply = e, {"envelope": [e.decision.code, e.decision.reason]}
            except Exception as e:
                raised, reply = e, {"raise": [type(e).__name__, str(e)]}
            child.send(reply, ctx._check_stop)
    finally:
        child.close(done)


def _observe(ctx: RunContext, m: dict) -> dict:
    w = ctx.observe(m["duration_s"])
    return {"start_s": w.start_s, "end_s": w.end_s, "counts": w.counts.tolist(), "dtype": w.counts.dtype.str,
            "events": w.events}


_CALLS: dict[str, Callable[[RunContext, dict], object]] = {
    "stim": lambda ctx, m: ctx.stim(m["channels"], Pulse(*m["pulse"])),
    "observe": _observe,
    "now": lambda ctx, m: ctx.device.now(),
    "info": lambda ctx, m: ctx.device.info(),
    "spec": lambda ctx, m: ctx.device.spec().as_dict(),
    "charge": lambda ctx, m: float(ctx.ledger.delivered_charge_nc),
    "start_recording": lambda ctx, m: ctx.device.start_recording(m["path"]),
    "stop_recording": lambda ctx, m: ctx.device.stop_recording(),
}


# ---------- a template file that is never imported here ----------

class _CheckedConfig:
    """Parameters checked by the template's own schema, in its process."""

    def __init__(self, target: dict, params: dict):
        answer = _ask({"do": "check", "target": target, "params": params})
        if "invalid" in answer:
            raise TemplateParamsError(answer["invalid"], answer["errors"])
        self._dump, self._plan = answer["config"], answer["plan"]
        # The runner acts on these two itself, so they are checked here as well.
        base = TemplateConfig(**{k: self._dump[k] for k in ("baseline_s", "record") if k in self._dump})
        self.baseline_s, self.record = base.baseline_s, base.record

    def model_dump(self, **_) -> dict:
        return dict(self._dump)


def load_isolated_file(path: str | Path) -> list[type[Template]]:
    """The templates in a Python file, without importing it here. What comes back stands in for each one: its
    limits and version are read, its parameters checked and its plan made in a process of its own, and a
    `LocalRunner` always runs it isolated."""
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"template file not found: {path}")
    found = []
    for about in _ask({"do": "describe", "target": {"file": str(path)}}):
        target = {"file": str(path), "id": about["id"]}

        def config(target=target, /, **params):
            return _CheckedConfig(target, params)

        def plan(self, cfg):
            return None if cfg._plan is None else [(t, ch, Pulse(*p)) for t, ch, p in cfg._plan]

        found.append(type("IsolatedTemplate", (Template,), {
            "__doc__": about["doc"], "id": str(about["id"]), "version": str(about["version"]),
            "title": str(about["title"]), "stimulates": bool(about["stimulates"]),
            "envelope": Policy.from_dict(about["envelope"]), "isolated_target": target,
            "Config": staticmethod(config), "plan": plan}))
    return found
