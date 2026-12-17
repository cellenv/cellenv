"""The run service: the server's only link to mosa-core.

One worker thread runs admitted jobs in order through LocalRunner.run_one, the same contract the
hosted gateway's scheduler uses. Every state change is written to the JobStore first, so a restart
loses nothing: QUEUED jobs are queued again, a job that was RUNNING is marked FAILED (INTERRUPTED)
because a half-delivered stimulation must never be replayed silently."""
from __future__ import annotations

import json
import logging
import threading
from importlib.metadata import entry_points
from pathlib import Path

from mosa import Job, JobState, LocalRunner, load_backend
from mosa.envelope import CultureStore, Policy, verify_chain
from mosa.templates import REGISTRY

from ..core.config import Settings
from ..core.logging import log
from ..schemas import AuditCheck, JobOut, PolicyOut, TemplateInfo, TemplateSchema
from .store import JobStore

logger = logging.getLogger("mosa.runs")


class UnknownTemplate(LookupError): ...
class UnknownJob(LookupError): ...


def _out(rec: dict) -> JobOut:
    return JobOut(id=rec["id"], template=rec["template"], params=rec["params"], state=rec["state"],
                  error=rec["error"], output_dir=rec["output_dir"], summary=rec["summary"])


class RunService:
    def __init__(self, settings: Settings):
        self.settings = settings
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        self.policy = Policy.load(str(settings.policy_file)) if settings.policy_file else None
        self._audit_key = settings.audit_key.get_secret_value().encode() if settings.audit_key else None
        self.backend = load_backend(settings.backend)
        self.runner = LocalRunner(self.backend, str(settings.runs_dir), policy=self.policy,
                                  culture_id=settings.culture_id,
                                  store=CultureStore(str(settings.culture_ledger)),  # daily budget survives restarts
                                  audit_key=self._audit_key)
        self.store = JobStore(settings.db_path)
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._running: str | None = None
        self._recover()
        self._worker = threading.Thread(target=self._loop, name="mosa-runner", daemon=True)
        self._worker.start()

    # lifecycle ------------------------------------------------------------
    def _save(self, job: Job) -> None:
        self.store.upsert(id=job.id, template=job.template.id, template_version=job.template.version,
                          params=job.params, state=job.state.value, error=job.error,
                          output_dir=job.output_dir, summary=job.summary)

    def _recover(self) -> None:
        for rec in self.store.by_state("RUNNING"):
            self.store.upsert(**{**_core(rec), "state": "FAILED",
                                 "error": "INTERRUPTED: server stopped while the job was running"})
            log(logger, logging.WARNING, "job interrupted by restart", job_id=rec["id"])
        for rec in self.store.by_state("QUEUED"):
            tpl = REGISTRY.get(rec["template"])
            if tpl is None or tpl.version != rec["template_version"]:
                self.store.upsert(**{**_core(rec), "state": "FAILED",
                                     "error": "TEMPLATE_CHANGED: template missing or upgraded while queued"})
                continue
            self.runner.queue.append(Job(tpl, rec["params"], id=rec["id"]))
        if self.runner.queue:
            log(logger, logging.INFO, "re-queued jobs after restart", count=len(self.runner.queue))
            self._wake.set()

    def shutdown(self, timeout: float = 30.0) -> None:
        """Stop taking jobs; let a running job finish (up to timeout) so its result is written."""
        self._stop.set()
        self._wake.set()
        self._worker.join(timeout)
        self.store.close()

    # health ---------------------------------------------------------------
    def readiness(self) -> dict[str, bool]:
        return {"database": self.store.ping(), "worker": self._worker.is_alive(),
                "runs_dir_writable": _writable(self.settings.runs_dir)}

    # templates ------------------------------------------------------------
    def templates(self) -> list[TemplateInfo]:
        return [TemplateInfo(id=t.id, version=t.version) for t in REGISTRY.values()]

    def template(self, template_id: str) -> TemplateSchema:
        tpl = REGISTRY.get(template_id)
        if tpl is None:
            raise UnknownTemplate(template_id)
        return TemplateSchema(**tpl.schema())

    # jobs -----------------------------------------------------------------
    def submit(self, template_id: str, params: dict) -> JobOut:
        tpl = REGISTRY.get(template_id)
        if tpl is None:
            raise UnknownTemplate(template_id)
        with self._lock:
            job = self.runner.submit(tpl, **params)   # schema + safety preflight happen here
            self._save(job)
        log(logger, logging.INFO, "job submitted", job_id=job.id, template=tpl.id, state=job.state.value,
            error=job.error)
        if job.state is JobState.QUEUED:
            self._wake.set()
        return _out(self.store.get(job.id))

    def list_jobs(self) -> list[JobOut]:
        return [_out(r) for r in self.store.list()]

    def _record(self, job_id: str) -> dict:
        rec = self.store.get(job_id)
        if rec is None:
            raise UnknownJob(job_id)
        return rec

    def get_job(self, job_id: str) -> JobOut:
        return _out(self._record(job_id))

    def _result_file(self, job_id: str, name: str) -> Path:
        rec = self._record(job_id)
        path = Path(rec["output_dir"]) / name if rec["output_dir"] else None
        if path is None or not path.exists():
            raise UnknownJob(job_id)
        return path

    def manifest(self, job_id: str) -> dict:
        return json.loads(self._result_file(job_id, "manifest.json").read_text())

    def audit(self, job_id: str) -> AuditCheck:
        path = self._result_file(job_id, "audit.jsonl")
        entries = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
        bad = verify_chain(entries, self._audit_key)
        return AuditCheck(job_id=job_id, entries=len(entries), intact=bad is None, first_bad_seq=bad)

    # policy / devices -----------------------------------------------------
    def policy_info(self) -> PolicyOut:
        if self.policy is None:
            return PolicyOut(source="template-only", policy=None)
        return PolicyOut(source=str(self.settings.policy_file), policy=self.policy.to_dict())

    @staticmethod
    def available_backends() -> list[str]:
        return ["sim"] + sorted({ep.name for ep in entry_points(group="mosa.backends")} - {"sim"})

    # worker ---------------------------------------------------------------
    def wait_idle(self, timeout: float = 60.0) -> None:
        """Block until nothing is queued or running (tests, graceful drain)."""
        import time
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if not self.runner.queue and self._running is None:
                return
            time.sleep(0.05)
        raise TimeoutError("runner did not go idle")

    def _loop(self) -> None:
        while not self._stop.is_set():
            self._wake.wait()
            while not self._stop.is_set():
                with self._lock:
                    if not self.runner.queue:
                        self._wake.clear()
                        break
                    job = self.runner.queue.pop(0)
                    job.state = JobState.RUNNING
                    self._running = job.id
                    self._save(job)
                log(logger, logging.INFO, "job started", job_id=job.id, template=job.template.id)
                try:
                    self.runner.run_one(job)
                except Exception as e:  # run_one records its own failures; this guards the worker itself
                    job.state, job.error = JobState.FAILED, f"{type(e).__name__}: {e}"
                    logger.exception("worker error")
                finally:
                    self._save(job)
                    self._running = None
                log(logger, logging.INFO, "job finished", job_id=job.id, state=job.state.value, error=job.error)


def _core(rec: dict) -> dict:
    return {k: rec[k] for k in ("id", "template", "template_version", "params", "state", "error",
                                "output_dir", "summary")}


def _writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write-probe"
        probe.write_text("")
        probe.unlink()
        return True
    except OSError:
        return False
