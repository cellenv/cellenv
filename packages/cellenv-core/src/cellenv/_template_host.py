"""The template's side of an isolated run: `python -m cellenv._template_host`, started by `cellenv.isolation`.

This process holds the template and one pipe to the process that started it. The device, the guard, the budgets
and the audit log are all over there; what a template calls here is a request, answered or refused there.

One JSON object per line. The first line says what to load and what to do with it."""
from __future__ import annotations

import builtins
import importlib
import json
import os
import sys
from numbers import Integral

import numpy as np

from .device import DeviceSpec, SpikeWindow, _plain_value
from .envelope import Decision, EnvelopeViolation


def _set_limit(name: str, want: int) -> bool:
    """One limit, soft and hard together so it cannot be put back up. False if this system will not set it."""
    import resource
    what = getattr(resource, name, None)
    if what is None:
        return False
    try:
        _soft, hard = resource.getrlimit(what)
        # Never above what this process already has: a lab that runs the agent under tighter limits keeps them.
        if hard != resource.RLIM_INFINITY:
            want = min(want, hard)
        resource.setrlimit(what, (want, want))
        return True
    except (OSError, ValueError):           # a limit this system will not set is not a reason to refuse the run
        return False


def apply_limits(limits: dict) -> list[str]:
    """What this process may use, set on itself. Returns the names of the limits this system would not set.

    POSIX only, and not every POSIX system sets every one: macOS refuses to cap address space at all; a limit on
    the heap is tried instead, which on the macOS this was checked on (26) is refused as well.
    """
    if os.name != "posix":
        return [k for k, v in limits.items() if k != "core_dumps" and v is not None]
    unset, memory = [], limits.get("memory_mb")
    if memory is not None and not (_set_limit("RLIMIT_AS", int(memory) * 1024 * 1024)
                                   or _set_limit("RLIMIT_DATA", int(memory) * 1024 * 1024)):
        unset.append("memory_mb")
    for key, name, unit in (("open_files", "RLIMIT_NOFILE", 1), ("file_size_mb", "RLIMIT_FSIZE", 1024 * 1024),
                            ("cpu_s", "RLIMIT_CPU", 1), ("processes", "RLIMIT_NPROC", 1)):
        value = limits.get(key)
        if value is not None and not _set_limit(name, int(value * unit)):
            unset.append(key)
    if not limits.get("core_dumps", False) and not _set_limit("RLIMIT_CORE", 0):
        unset.append("core_dumps")
    return unset


def _plain(x):
    """numpy scalars as Python numbers. A fractional channel stays fractional: the guard must see it to deny it."""
    return int(x) if isinstance(x, Integral) else float(x)


class Pipe:
    def __init__(self) -> None:
        """Take the pipe off stdin and stdout, so what a template prints goes to stderr and not into it."""
        fd_in, fd_out = os.dup(0), os.dup(1)
        null = os.open(os.devnull, os.O_RDONLY)
        os.dup2(null, 0)
        os.close(null)
        os.dup2(2, 1)
        if sys.platform == "win32":
            import msvcrt
            for fd in (fd_in, fd_out):
                msvcrt.setmode(fd, os.O_BINARY)
        self._in, self._out = os.fdopen(fd_in, "rb"), os.fdopen(fd_out, "wb")
        self.raised: Exception | None = None        # the last refusal or device error passed on to the template

    def send(self, msg: dict) -> None:
        self._out.write(json.dumps(msg, separators=(",", ":"), default=_plain_value).encode() + b"\n")
        self._out.flush()

    def receive(self) -> dict:
        line = self._in.readline()
        if not line:
            os._exit(0)                             # nobody is left to run this for
        return json.loads(line)

    def call(self, op: str, **args):
        self.send({"op": op, **args})
        reply = self.receive()
        if "envelope" in reply:
            self.raised = EnvelopeViolation(Decision(False, *reply["envelope"]))
        elif "raise" in reply:
            name, text = reply["raise"]
            cls = getattr(builtins, name, None)     # so `except OSError` in a template still works
            try:
                self.raised = cls(text) if issubclass(cls, Exception) else RuntimeError(f"{name}: {text}")
            except TypeError:
                self.raised = RuntimeError(f"{name}: {text}")
        else:
            return reply["ok"]
        raise self.raised


class HostedDevice:
    """`ctx.device` in an isolated run: the `Device` interface, every call made on the other side."""

    def __init__(self, pipe: Pipe, ctx: HostedContext, channel_count: int, is_simulated: bool):
        self._pipe, self._ctx = pipe, ctx
        self.channel_count, self.is_simulated = channel_count, is_simulated

    def now(self) -> float:
        return self._pipe.call("now")

    def stim(self, channels, pulse) -> float:
        return self._ctx.stim(channels, pulse)

    def observe(self, duration_s: float) -> SpikeWindow:
        return self._ctx.observe(duration_s)

    def start_recording(self, path: str) -> None:
        self._pipe.call("start_recording", path=str(path))

    def stop_recording(self) -> str | None:
        return self._pipe.call("stop_recording")

    def info(self) -> dict:
        return self._pipe.call("info")

    def spec(self) -> DeviceSpec:
        """The adapter's own spec, read on the other side. A template that checks the device it is on needs
        this as much in its own process as in the runner's."""
        return DeviceSpec.from_dict(self._pipe.call("spec"))

    def close(self) -> None:
        raise RuntimeError("the runner closes the device when the run ends; a template must not")


class HostedLedger:
    """`ctx.ledger` in an isolated run: the policy in force, and what the guard has let through so far.

    The policy is a copy of the guard's own, sent once: it does not change while a run is on. The charge is
    asked for each time, because the guard on the other side is the only one counting."""

    def __init__(self, pipe: Pipe, policy: dict):
        from cellenv_envelope.policy import Policy
        self._pipe = pipe
        self.policy = Policy.from_dict(dict(policy))

    @property
    def delivered_charge_nc(self) -> float:
        return float(self._pipe.call("charge"))


class HostedContext:
    """What `RunContext` offers a template, over the pipe."""

    def __init__(self, pipe: Pipe, config, device: dict, policy: dict | None = None):
        self._pipe, self.config = pipe, config
        self.device = HostedDevice(pipe, self, **device)
        self.ledger = HostedLedger(pipe, policy or {})

    def stim(self, channels, pulse) -> float:
        return self._pipe.call("stim", channels=[_plain(c) for c in channels],
                               pulse=[_plain(pulse.width_us), _plain(pulse.amplitude_ua)])

    def observe(self, duration_s: float) -> SpikeWindow:
        w = self._pipe.call("observe", duration_s=float(duration_s))
        return SpikeWindow(w["start_s"], w["end_s"], np.array(w["counts"], dtype=w["dtype"]),
                           [(t, c) for t, c in w["events"]])

    def emit(self, kind: str, **data) -> None:
        self._pipe.send({"op": "emit", "kind": kind, "data": data})     # no answer to wait for

    def progress(self, done: int, total: int, phase: str = "trials") -> None:
        self.emit("progress", phase=phase, done=done, total=total)


def _load(target: dict) -> list:
    if "file" in target:
        from .templates import load_template_file
        found = load_template_file(target["file"])
        return [t for t in found if target.get("id") in (None, t.id)]
    obj = importlib.import_module(target["module"])
    for part in target["name"].split("."):
        obj = getattr(obj, part)
    return [obj]


def _about(tpl) -> dict:
    return {"id": tpl.id, "version": tpl.version, "title": tpl.title, "doc": tpl.__doc__,
            "stimulates": tpl.stimulates, "envelope": tpl.envelope.to_dict()}


def _checked(tpl, params: dict) -> dict:
    from pydantic import ValidationError
    try:
        cfg = tpl.Config(**params)
    except ValidationError as e:
        return {"invalid": str(e), "errors": [{"loc": [str(x) for x in d["loc"]], "type": d["type"], "msg": d["msg"]}
                                              for d in e.errors()]}
    plan = tpl().plan(cfg)
    if plan is not None:
        plan = [[_plain(t), [_plain(c) for c in ch], [_plain(p.width_us), _plain(p.amplitude_ua)]] for t, ch, p in plan]
    return {"config": cfg.model_dump(mode="json"), "plan": plan}


def main() -> None:
    pipe = Pipe()
    task = pipe.receive()
    # Before the template is loaded: importing it is its code too. The caller is told what this system refused.
    pipe.send({"op": "limits", "unset": apply_limits(task.get("limits") or {})})
    sys.path.extend(p for p in task["path"] if p not in sys.path)      # find the template where the caller did
    try:
        found = _load(task["target"])
        if task["do"] == "describe":
            pipe.send({"op": "done", "result": [_about(t) for t in found]})
            return
        [tpl] = found
        if task["do"] == "check":
            pipe.send({"op": "done", "result": _checked(tpl, task["params"])})
            return
        if [tpl.id, tpl.version] != task["expect"]:
            raise RuntimeError(f"expected template {'@'.join(task['expect'])}, found {tpl.id}@{tpl.version}")
        ctx = HostedContext(pipe, tpl.Config(**task["params"]), task["device"], task.get("policy"))
        pipe.send({"op": "done", "result": tpl().run(ctx)})
    except Exception as e:
        pipe.send({"op": "error", "error": f"{type(e).__name__}: {e}", "passed_on": e is pipe.raised})


if __name__ == "__main__":
    main()
