"""Local run queue and the Cellenv result package format (manifest + summary + ledger + events)."""
from __future__ import annotations

import enum
import hashlib
import json
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from . import provenance
from .device import Backend
from .envelope import AuditLog, CultureStore, Envelope, EnvelopeViolation, Guard
from .template import Cancelled, RunContext, Template, firing_stats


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
                 store: CultureStore | None = None, audit_key: bytes | None = None):
        self.backend, self.out_root = backend, Path(out_root)
        self.device_options = device_options or {}
        self.queue: list[Job] = []
        self.site_policy, self.culture_id, self.health = policy, culture_id, health
        self.store = store if store is not None else CultureStore()
        self.audit_key = audit_key

    def policy_for(self, template: type[Template]) -> Envelope:
        """Template envelope intersected with the site/lab policy: the strictest limit wins."""
        return template.envelope if self.site_policy is None else self.site_policy.intersect(template.envelope)

    def _guard(self, template, audit=None) -> Guard:
        return Guard(self.policy_for(template), self.culture_id, self.health, store=self.store,
                     audit=audit if audit is not None else AuditLog(self.audit_key))

    def submit(self, template: type[Template], **params) -> Job:
        job = Job(template, params)
        try:
            template.Config(**params)
        except Exception as e:                       # schema errors never reach the queue
            job.state, job.error = JobState.REJECTED, f"SPEC_INVALID: {e}"
            return job
        plan = template().plan(template.Config(**params))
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
        `on_event(dict)` streams events live; `should_stop()` cancels at the next stim/observe."""
        from . import __version__
        tpl = job.template
        cfg = tpl.Config(**job.params)
        out = self.out_root / f"{tpl.id}-{job.id}"
        out.mkdir(parents=True, exist_ok=True)
        job.output_dir, job.state = str(out), JobState.RUNNING
        started = time.time()
        device = self.backend.open(**self.device_options)
        guard = self._guard(tpl)
        ctx = RunContext(device, cfg, guard, on_event, should_stop)   # second safety check, at every stimulation
        try:
            if cfg.record:
                device.start_recording(str(out / "recording"))
            pre = firing_stats(device.observe(cfg.baseline_s)) if cfg.baseline_s else None
            summary = tpl().run(ctx)
            post = firing_stats(device.observe(cfg.baseline_s)) if cfg.baseline_s else None
            if cfg.record:
                device.stop_recording()   # the recording file is listed with the other artifacts
            job.state, job.summary = JobState.COMPLETED, summary
        except Cancelled as c:
            if cfg.record:
                device.stop_recording()   # the recording file is listed with the other artifacts
            why = str(c)
            # A user cancel is CANCELLED; anything else that stops the run (a lease ending) is a failure.
            job.state = JobState.CANCELLED if why.startswith("CANCELLED") else JobState.FAILED
            job.error = why
            pre = post = None; summary = None
        except EnvelopeViolation as e:
            job.state, job.error = JobState.FAILED, f"SAFETY_ENVELOPE: {e}"
            pre = post = None; summary = None
        except Exception as e:
            job.state, job.error = JobState.FAILED, f"{type(e).__name__}: {e}"
            pre = post = None; summary = None
        finally:
            device.close()
        files = {
            "cellenv_result.json": {"state": job.state.value, "error": job.error, "summary": summary},
            "baseline_pre.json": pre, "baseline_post.json": post,
            # Which software carried the run out, in the same spirit as the policy digest beside it: the
            # full component list here, its digest in the manifest, so the manifest stays readable.
            "environment.json": provenance.environment(),
            # The limits that actually applied, not only their digest. A result that records a digest and
            # nothing else cannot be re-examined without the file it was taken from, and the policy in
            # force on a device is the stack -- lab, device and template intersected -- which exists
            # nowhere as a file. Recording it makes the digest checkable from the package alone.
            "policy.json": guard.base_policy.to_dict(),
        }
        for name, data in files.items():
            (out / name).write_text(json.dumps(data, indent=1))
        (out / "stim_ledger.jsonl").write_text("".join(json.dumps(e) + "\n" for e in ctx.ledger.entries))
        (out / "audit.jsonl").write_text(guard.audit.to_jsonl())
        (out / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in ctx.events))
        artifacts = sorted(p for p in out.iterdir() if p.name != "manifest.json")
        manifest = {
            "format": "cellenv-result/1", "job_id": job.id, "state": job.state.value,
            "template": {"id": tpl.id, "version": tpl.version}, "params": cfg.model_dump(),
            "cellenv_core": __version__, "device": device.info(), "simulated": device.is_simulated,
            "environment": provenance.environment(full=False),
            "started_at": started, "ended_at": time.time(),
            "total_charge_nc": round(ctx.ledger.total_charge_nc, 4),
            "safety": {"policy": {"id": guard.base_policy.id, "version": guard.base_policy.version,
                                  "digest": guard.base_policy.digest},
                       "culture": self.culture_id, "health": self.health,
                       "denied": guard.denied, "failed": guard.failed, "audit_head": guard.audit.head},
            "files": [{"name": p.name, "bytes": p.stat().st_size, "sha256": _sha256(p)} for p in artifacts],
        }
        (out / "manifest.json").write_text(json.dumps(manifest, indent=1))
        return job
