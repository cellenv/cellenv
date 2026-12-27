"""Local run queue and the Cellenv result package format (manifest + summary + ledger + events)."""
from __future__ import annotations

import contextlib
import enum
import hashlib
import json
import os
import time
import uuid
from dataclasses import dataclass, field, replace
from pathlib import Path

from cellenv_envelope.audit import GENESIS as _GENESIS

from . import provenance
from .device import Backend, Device, SpikeWindow, info_of, merge_windows
from .envelope import AuditLog, CultureStore, Envelope, EnvelopeViolation, Guard
from .isolation import Limits, TemplateError, run_isolated, target_of
from .template import _NOTHING_LEFT, MAX_STOP_S, Cancelled, RunContext, Template, firing_stats
from .terms import describe_culture

try:
    import fcntl
except ImportError:                 # Windows
    fcntl = None
    import msvcrt


class JobState(str, enum.Enum):
    QUEUED = "QUEUED"; RUNNING = "RUNNING"; COMPLETED = "COMPLETED"; REJECTED = "REJECTED"; FAILED = "FAILED"
    CANCELLED = "CANCELLED"


@dataclass
class Job:
    template: type[Template]
    params: dict
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    state: JobState = JobState.QUEUED
    error: str | None = None
    output_dir: str | None = None
    summary: dict | None = None


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class LocalRunner:
    """Runs jobs one at a time on one backend; the gateway's scheduler replaces this in production."""

    def __init__(self, backend: Backend, out_root: str = "cellenv-runs", device_options: dict | None = None,
                 policy: Envelope | None = None, culture_id: str = "unassigned", health: float = 1.0,
                 store: CultureStore | None = None, audit_key: bytes | None = None, isolate: bool = False,
                 culture_info: dict | None = None, max_stop_s: float = MAX_STOP_S,
                 isolation_limits: Limits | None = None):
        """`isolate` runs each template in a process of its own, without the device or the guard in reach
        (`cellenv.isolation`). `culture_info` says what is in the dish (`cellenv.terms.describe_culture`); it goes
        into the result and takes no part in what the guard decides. `max_stop_s` is the longest a stop may
        take: no observation runs longer than this without looking at `should_stop` again. `isolation_limits`
        is what such a process may use (`cellenv.isolation.Limits`); the defaults apply when it is not given."""
        self.backend, self.out_root = backend, Path(out_root)
        self.device_options = device_options or {}
        self.queue: list[Job] = []
        if not 0.0 <= health <= 1.0:
            raise ValueError(f"health must be between 0 and 1, got {health}")
        self.site_policy, self.culture_id, self.health = policy, culture_id, health
        self.store = store if store is not None else CultureStore()
        self.audit_key = audit_key
        self.isolate = isolate
        self.isolation_limits = isolation_limits or Limits()
        self.culture_info = describe_culture(**culture_info) if culture_info else None
        if not max_stop_s > 0:
            raise ValueError(f"max_stop_s must be more than 0, got {max_stop_s}")
        self.max_stop_s = max_stop_s

    def policy_for(self, template: type[Template]) -> Envelope:
        """Template envelope intersected with the site/lab policy: the strictest limit wins."""
        return template.envelope if self.site_policy is None else self.site_policy.intersect(template.envelope)

    def _guard(self, template, audit=None, device_channels: int | None = None) -> Guard:
        policy = self.policy_for(template)
        if device_channels is not None and device_channels < policy.channel_count:
            # The open device has fewer channels than the policy was written for. It is one more layer, and
            # the policy recorded with the run says so.
            policy = replace(policy, id=f"{policy.id}&device-{device_channels}ch", channel_count=device_channels,
                             blocked_channels=frozenset(c for c in policy.blocked_channels if c < device_channels))
        return Guard(policy, self.culture_id, self.health, store=self.store,
                     audit=audit if audit is not None else AuditLog(self.audit_key))

    def _isolated(self, template: type[Template]) -> bool:
        return self.isolate or getattr(template, "isolated_target", None) is not None

    def submit(self, template: type[Template], **params) -> Job:
        job = Job(template, params)
        try:
            cfg = template.Config(**params)
            if self._isolated(template):
                target_of(template)                  # refused now if another process could not find it
        except Exception as e:                       # schema errors never reach the queue
            job.state, job.error = JobState.REJECTED, f"SPEC_INVALID: {e}"
            return job
        plan = template().plan(cfg)
        if plan is not None:                         # first safety check, before the queue
            d = self._guard(template).preflight(plan)
            if not d.allowed:
                job.state, job.error = JobState.REJECTED, f"SAFETY_ENVELOPE: {d.code}: {d.reason}"
                return job
        self.queue.append(job)
        return job

    def run_all(self) -> list[Job]:
        done = []
        while self.queue:
            done.append(self.run_one(self.queue.pop(0)))
        return done

    def run_one(self, job: Job, on_event=None, should_stop=None) -> Job:
        """Run one admitted job now and write its result package. Schedulers (cellenv-server, the hosted
        gateway) own the queue and call this; `run_all` is the simple in-process loop.
        `on_event(dict)` streams events live; `should_stop()` cancels at the next stim/observe.

        However the run ends there is a package saying so. The audit log and the events are written as they
        happen, and `run.json` marks the folder as unfinished until the manifest is there, so a run whose
        process died can be closed by `recover_run`."""
        from . import __version__
        tpl = job.template
        cfg = tpl.Config(**job.params)
        out = self.out_root / f"{tpl.id}-{job.id}"
        if (out / _RUN_RECORD).exists() or (out / _MANIFEST).exists():
            raise FileExistsError(f"{out} already holds a run; a job is never run twice")
        out.mkdir(parents=True, exist_ok=True)
        record = {
            "job_id": job.id, "template": {"id": tpl.id, "version": tpl.version}, "params": cfg.model_dump(),
            "cellenv_core": __version__, "device": {"backend": self.backend.name, "opened": False},
            "simulated": self.backend.name == "sim", "environment": provenance.environment(full=False),
            "started_at": time.time(),
            "safety": {"policy": _policy_ref(self.policy_for(tpl)), "culture": self.culture_id, "health": self.health,
                       "isolated": self._isolated(tpl)},
        }
        if self.culture_info:
            record["culture"] = {"id": self.culture_id, **self.culture_info}
        with _RunLock(out):
            interrupt = self._execute(job, cfg, out, record, on_event, should_stop)
        _clear_run_marks(out)
        if interrupt is not None:
            raise interrupt
        return job

    def _baseline_after(self, device: Device, seconds: float, should_stop) -> SpikeWindow:
        """The activity the run leaves behind, recorded in slices so a stop is seen within `max_stop_s`.

        A stop here cuts the recording short and keeps what it has: the experiment itself is already over,
        and a shorter measurement of what the run left behind is worth more than none."""
        windows, left = [], seconds
        while left > _NOTHING_LEFT:
            step = min(self.max_stop_s, left)
            windows.append(device.observe(step))
            left -= step
            if should_stop is not None and should_stop():
                break
        return merge_windows(windows)

    def _execute(self, job: Job, cfg, out: Path, record: dict, on_event, should_stop) -> BaseException | None:
        """Everything between marking the folder and writing the manifest. Returns a Ctrl-C or exit that
        stopped the run, for the caller to raise once the record is complete."""
        tpl = job.template
        _write_json(out / _RUN_RECORD, record)
        # Which software carried the run out, in the same spirit as the policy digest beside it: the
        # full component list here, its digest in the manifest, so the manifest stays readable.
        _write_json(out / "environment.json", provenance.environment())
        job.output_dir, job.state = str(out), JobState.RUNNING
        audit = AuditLog(self.audit_key, out / "audit.jsonl")
        device = guard = interrupt = None
        recording = False
        pre = post = summary = None

        with open(out / "events.jsonl", "x", encoding="utf-8") as events:
            def keep(event: dict) -> None:
                events.write(json.dumps(event) + "\n")
                events.flush()
                if on_event is not None:
                    on_event(event)

            try:
                try:
                    device = _open_from(self.backend, self.device_options)
                except Exception as e:
                    raise _DeviceOpenError(f"DEVICE_OPEN: {type(e).__name__}: {e}") from e
                # int(), because an adapter built on arrays has a numpy integer here and a policy built
                # from one cannot be written out: its digest is taken from JSON.
                guard = self._guard(tpl, audit, int(device.channel_count))
                record.update(device=_device_record(device), simulated=device.is_simulated)
                record["safety"]["policy"] = _policy_ref(guard.base_policy)
                _write_json(out / _RUN_RECORD, record)
                # The limits that actually applied, not only their digest. A result that records a digest and
                # nothing else cannot be re-examined without the file it was taken from, and the policy in
                # force on a device is the stack -- lab, device and template intersected -- which exists
                # nowhere as a file. Recording it makes the digest checkable from the package alone.
                _write_json(out / "policy.json", guard.base_policy.to_dict())
                # second safety check, at every stimulation
                ctx = RunContext(device, cfg, guard, keep, should_stop, self.max_stop_s)
                if cfg.record:
                    device.start_recording(str(out / "recording"))
                    recording = True
                pre = firing_stats(ctx.observe(cfg.baseline_s)) if cfg.baseline_s else None
                if self._isolated(tpl):
                    result = run_isolated(tpl, cfg.model_dump(mode="json"), ctx, self.isolation_limits)
                else:
                    result = tpl().run(ctx)
                json.dumps(result)                  # a summary that cannot be written fails here, not at the end
                summary = result
                post = firing_stats(self._baseline_after(device, cfg.baseline_s, should_stop)) if cfg.baseline_s else None
                job.state = JobState.COMPLETED
            except Cancelled as c:
                # A user cancel is CANCELLED; anything else that stops the run (a lease ending) is a failure.
                job.error = str(c)
                job.state = JobState.CANCELLED if job.error.startswith("CANCELLED") else JobState.FAILED
            except EnvelopeViolation as e:
                job.state, job.error = JobState.FAILED, f"SAFETY_ENVELOPE: {e}"
            except (_DeviceOpenError, TemplateError) as e:
                job.state, job.error = JobState.FAILED, str(e)
            except Exception as e:
                job.state, job.error = JobState.FAILED, f"{type(e).__name__}: {e}"
            except BaseException as e:              # Ctrl-C, or the interpreter shutting down
                job.state, job.error = JobState.CANCELLED, f"CANCELLED: interrupted ({type(e).__name__})"
                interrupt = e

            # What the device says about the run is truer at the end than at the start: a replay that read
            # past its recording, or a count that moved, belongs in the manifest as it finished. An adapter
            # that cannot answer now keeps what it said when it opened.
            if device is not None:
                with contextlib.suppress(Exception):
                    record.update(device=_device_record(device), simulated=device.is_simulated)

            # The recording file is listed with the other artifacts, so it is closed before they are counted.
            # A device that cannot be stopped or closed is in a state nobody has confirmed, so the run is not
            # COMPLETED, whatever it measured; its summary is kept.
            for code, needed, stop in (("DEVICE_STOP_RECORDING", recording, lambda: device.stop_recording()),
                                       ("DEVICE_CLOSE", device is not None, lambda: device.close())):
                if not needed:
                    continue
                try:
                    stop()
                except Exception as e:
                    why = f"{code}: {type(e).__name__}: {e}"
                    job.error = f"{job.error}; {why}" if job.error else why
                    if job.state == JobState.COMPLETED:
                        job.state = JobState.FAILED

        job.summary = summary
        if guard is None:                           # the device never opened: a log that says only what applied
            guard = self._guard(tpl, audit)
            _write_json(out / "policy.json", guard.base_policy.to_dict())
        audit.close()
        _write_package(out, record, job.state, job.error, audit.entries, summary, pre, post, time.time())
        return interrupt


# ---------- the result package ----------

_MANIFEST = "manifest.json"
_RUN_RECORD = "run.json"             # in the folder while a run is unfinished, and only then
_LOCK = "run.lock"
_VALIDATION_SPEC = "cellenv-validation/1"
"""The summary shape that is also written as `validation.json`. Kept as a string rather than imported from
the template, so a package whose validation template was replaced still reads and writes the same file."""
_NOT_ARTIFACTS = frozenset({_MANIFEST, _MANIFEST + ".tmp", _RUN_RECORD, _RUN_RECORD + ".tmp", _LOCK})


def _device_record(device) -> dict:
    """A device's own account of itself, with the channel count filled in.

    Every device has `channel_count`; not every `info()` mentions it, and a reader that needs the size of
    the array -- the share of it that is alive, for one -- has nowhere else to get it.

    An `info()` that answers with something other than a dict is read as having said nothing. It is a
    thing an adapter does, and a run that measured fine should not fail over how its adapter describes
    itself; the count below is filled in either way, so the manifest still carries the size of the array.
    A count that is a numpy integer counts as a number, since that is what an adapter built on arrays has.
    """
    info = info_of(device)
    count = getattr(device, "channel_count", None)
    with contextlib.suppress(TypeError, ValueError, OverflowError):
        if not isinstance(info.get("channel_count"), (str, bytes, bool, type(None))):
            info["channel_count"] = int(info["channel_count"])      # a numpy integer, as JSON can hold it
    if not info.get("channel_count") and not isinstance(count, (str, bytes, bool)):
        with contextlib.suppress(TypeError, ValueError, OverflowError):
            whole = int(count)                      # a numpy integer is a number here; a string is not
            if whole > 0:
                info["channel_count"] = whole
    return info


class _DeviceOpenError(RuntimeError):
    pass


def _open_from(backend, options: dict):
    """`backends.open_device` for the backend the runner already holds, so a run names the options too."""
    from .backends import _open_from as opener
    return opener(backend, options)


class _RunLock:
    """Held for as long as a run is alive, and released by the operating system if its process dies. This is
    how `recover_run` tells a run that is still going from one that was cut off."""

    def __init__(self, out: Path):
        self.path = out / _LOCK

    def __enter__(self) -> _RunLock:
        self._f = open(self.path, "a+b")
        try:
            if fcntl is not None:
                fcntl.flock(self._f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            else:
                self._f.seek(0)
                msvcrt.locking(self._f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            self._f.close()
            raise RunInProgress(f"{self.path.parent} is still running") from None
        return self

    def __exit__(self, *exc) -> None:
        if fcntl is None:
            self._f.seek(0)
            msvcrt.locking(self._f.fileno(), msvcrt.LK_UNLCK, 1)
        self._f.close()


def _clear_run_marks(out: Path) -> None:
    for name in (_RUN_RECORD, _LOCK):
        (out / name).unlink(missing_ok=True)


def _policy_ref(policy: Envelope) -> dict:
    return {"id": policy.id, "version": policy.version, "digest": policy.digest}


def _plain(value):
    """A number, or an array of them, as JSON can hold it.

    A numpy integer or float is a number everywhere except in `json`, and a result package that cannot be
    written is a run that measured fine and then failed. An array of them -- a firmware an adapter reports
    as `array([1, 2])`, say -- becomes the list it already is. Anything else still raises, because a
    package has to say what it holds and not whatever `str()` makes of it.
    """
    item = getattr(value, "item", None)
    if callable(item):
        try:
            plain = item()
        except ValueError:                  # an array of more than one: it is a list, not a number
            plain = None
        if isinstance(plain, (int, float, str, bool)) or (plain is None and not hasattr(value, "tolist")):
            return plain
    listed = getattr(value, "tolist", None)
    if callable(listed):
        return listed()
    raise TypeError(f"a result package cannot hold {type(value).__name__}")


def _write_json(path: Path, data) -> None:
    """Whole or not at all: a reader never finds half a file, even if the process dies here."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, default=_plain))
    os.replace(tmp, path)


def _write_package(out: Path, record: dict, state: JobState, error: str | None, entries: list[dict],
                   summary: dict | None, pre: dict | None, post: dict | None, ended_at: float) -> dict:
    """The rest of the package around an audit log that is already in the folder, manifest last."""
    _write_json(out / "cellenv_result.json", {"state": state.value, "error": error, "summary": summary})
    # A validation's summary is its record, and it is written out as a file of its own: a later run's
    # manifest points at it by job id and digest, which only works if it is one file with one hash.
    if isinstance(summary, dict) and summary.get("spec") == _VALIDATION_SPEC:
        _write_json(out / "validation.json", summary)
    _write_json(out / "baseline_pre.json", pre)
    _write_json(out / "baseline_post.json", post)
    stims = {e["seq"]: e for e in entries if e["kind"] == "stim"}
    (out / "stim_ledger.jsonl").write_text("".join(json.dumps(e) + "\n" for e in stims.values()))
    delivered = [e["stim_seq"] for e in entries if e["kind"] == "stim_delivered"]
    failed = sum(1 for e in entries if e["kind"] == "stim_failed")
    artifacts = sorted(p for p in out.iterdir() if p.name not in _NOT_ARTIFACTS)
    manifest = {
        "format": "cellenv-result/1", "job_id": record["job_id"], "state": state.value,
        "template": record["template"], "params": record["params"], "cellenv_core": record["cellenv_core"],
        "device": record["device"], "simulated": record["simulated"], "environment": record["environment"],
        "started_at": record["started_at"], "ended_at": ended_at,
        **({"culture": record["culture"]} if "culture" in record else {}),
        # What was admitted, which is what budgets count. What the device confirmed is under `safety`.
        "total_charge_nc": round(sum(e["charge_nc"] for e in stims.values()), 4),
        "safety": {**record["safety"],
                   "denied": sum(1 for e in entries if e["kind"] == "deny"), "failed": failed,
                   "delivered_charge_nc": round(sum(stims[s]["charge_nc"] for s in delivered), 4),
                   "unconfirmed": len(stims) - len(delivered) - failed,
                   "audit_head": entries[-1]["hash"] if entries else _GENESIS},
        "files": [{"name": p.name, "bytes": p.stat().st_size, "sha256": _sha256(p)} for p in artifacts],
    }
    _write_json(out / _MANIFEST, manifest)
    return manifest


# ---------- runs whose process died ----------

class RunInProgress(RuntimeError):
    """The run is still going in some process, so there is nothing to recover."""


def unfinished_runs(root: str | Path) -> list[Path]:
    """Folders of runs that started and have no manifest: still running, or cut off."""
    base = Path(root)
    if not base.is_dir():
        return []
    return sorted(d for d in base.iterdir() if (d / _RUN_RECORD).is_file() and not (d / _MANIFEST).is_file())


def recover_run(folder: str | Path) -> dict:
    """Close a run whose process died, from what it had written, and return the manifest.

    The run becomes FAILED with INTERRUPTED. Nothing is run again and no measurement is made up: the package
    holds the pulses that were admitted, which of them the device confirmed, and the events up to that point.
    Raises `RunInProgress` if the run is still alive."""
    out = Path(folder)
    if not (out / _RUN_RECORD).is_file():
        raise FileNotFoundError(f"{out} holds no unfinished run")
    with _RunLock(out):
        if (out / _MANIFEST).is_file():              # finished, and died before tidying up
            manifest = json.loads((out / _MANIFEST).read_text())
        else:
            record = json.loads((out / _RUN_RECORD).read_text())
            seen = [p.stat().st_mtime for p in (out / "audit.jsonl", out / "events.jsonl", out / _RUN_RECORD) if p.exists()]
            entries = _whole_lines(out / "audit.jsonl")
            _whole_lines(out / "events.jsonl")
            manifest = _write_package(out, record, JobState.FAILED,
                                      "INTERRUPTED: the process running this stopped before the run ended",
                                      entries, None, None, None, max(seen))
    _clear_run_marks(out)
    return manifest


def _whole_lines(path: Path) -> list[dict]:
    """The records in a file that was being appended to when its writer died. A last line cut short was never
    acted on -- the guard returns only once its entry is written -- so it is dropped, from the file too."""
    data = path.read_bytes() if path.exists() else b""
    whole = data[:data.rfind(b"\n") + 1]
    rows = [json.loads(line) for line in whole.splitlines() if line.strip()]
    if whole != data or not path.exists():
        path.write_bytes(whole)
    return rows
