import asyncio
import io
import json
import shutil
import tarfile
import tempfile
from pathlib import Path

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, StreamingResponse
from starlette.background import BackgroundTask

from ...schemas import CancelRequest, JobRequest
from ...services.jobs import TERMINAL, JobError
from ..deps import LabDep, User

router = APIRouter(prefix="/jobs", tags=["jobs"])


def _err(e: JobError) -> HTTPException:
    """A reason of its own (NO_ELIGIBLE_CULTURE, STUDY_MISMATCH, ...) goes where clients read it,
    next to the message; anything else the error carries stays under `detail`."""
    out: dict = {"message": str(e)}
    rest = e.detail
    if isinstance(rest, dict) and "code" in rest:
        out["code"] = rest["code"]
        rest = {k: v for k, v in rest.items() if k != "code"}
    if rest:
        out["detail"] = rest
    return HTTPException(e.status, out)


@router.post(":validate")
def validate(req: JobRequest, lab: LabDep, user: User) -> dict:
    """Preflight without submitting: every check with its limit, the layer that set it, a fix if
    one parameter change would pass, the estimate, the culture budget and the queue position."""
    try:
        return lab.jobs.validate(req.model_dump())
    except JobError as e:
        raise _err(e) from None


@router.post("", status_code=202)
def submit(req: JobRequest, lab: LabDep, user: User,
           idempotency_key: str = Header(..., alias="Idempotency-Key",
                                         description="any unique string; a retry with the same key returns the same job")) -> dict:
    """Submit. The response is the job: QUEUED, or REJECTED with the reason (SPEC_INVALID, SAFETY_ENVELOPE)."""
    try:
        return lab.jobs.submit(user, req.model_dump(), idempotency_key)
    except JobError as e:
        raise _err(e) from None


@router.get("")
def list_jobs(lab: LabDep, user: User, state: str | None = None, culture: str | None = None,
              device: str | None = None, template: str | None = None, limit: int = Query(100, le=500)) -> list[dict]:
    return lab.jobs.list(state=state, culture=culture, device=device, template=template, limit=limit)


@router.get("/{job_id}")
def get_job(job_id: str, lab: LabDep, user: User) -> dict:
    job = lab.jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "no such job")
    return {**job, "events": lab.jobs.events(job_id)[-50:]}


@router.post("/{job_id}:cancel")
def cancel(job_id: str, body: CancelRequest, lab: LabDep, user: User) -> dict:
    """Queued: cancelled at once. Running: stops at the next stimulation boundary, within `CELLENV_MAX_STOP_S`
    seconds (2 by default) even in the middle of a long recording; data so far is kept."""
    try:
        return lab.jobs.cancel(user, job_id, body.reason)
    except JobError as e:
        raise _err(e) from None


@router.get("/{job_id}/events")
async def events(job_id: str, request: Request, lab: LabDep, user: User, after: int = -1):
    """Server-sent events: history after `after`, then live events until the job ends."""
    if lab.jobs.get(job_id) is None:
        raise HTTPException(404, "no such job")
    q = lab.jobs.bus.subscribe(job_id)

    async def stream():
        try:
            last = after
            for ev in lab.jobs.events(job_id, after):
                last = ev["seq"]
                yield f"id: {ev['seq']}\nevent: {ev['kind']}\ndata: {json.dumps(ev)}\n\n"
            while True:
                job = lab.jobs.get(job_id)
                if job is None or (job["state"] in TERMINAL and q.empty()):
                    yield "event: end\ndata: {}\n\n"
                    return
                if await request.is_disconnected():
                    return
                try:
                    ev = await asyncio.wait_for(q.get(), timeout=15)
                except TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                if ev["seq"] <= last:
                    continue
                last = ev["seq"]
                yield f"id: {ev['seq']}\nevent: {ev['kind']}\ndata: {json.dumps(ev)}\n\n"
        finally:
            lab.jobs.bus.unsubscribe(job_id, q)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.get("/{job_id}/results")
def results(job_id: str, lab: LabDep, user: User) -> dict:
    """Summary, manifest, baselines, per-channel map, trial series, the previous run on the same
    culture for comparison, and the safety record (lab chain entries + this run's pulse chain)."""
    try:
        return lab.jobs.results(job_id)
    except JobError as e:
        raise _err(e) from None


@router.get("/{job_id}/manifest")
def manifest(job_id: str, lab: LabDep, user: User) -> dict:
    job = lab.jobs.get(job_id)
    if job is None or job["manifest"] is None:
        raise HTTPException(404, "no manifest yet")
    return job["manifest"]


@router.get("/{job_id}/files/{name}")
def file(job_id: str, name: str, lab: LabDep, user: User):
    try:
        return FileResponse(lab.jobs.result_file(job_id, name), filename=name)
    except JobError as e:
        raise _err(e) from None


@router.get("/{job_id}/bundle")
def bundle(job_id: str, lab: LabDep, user: User):
    """The whole result folder as .tar.gz (the file name says when it is simulated data)."""
    job = lab.jobs.get(job_id)
    if job is None or not job["output_dir"]:
        raise HTTPException(404, "no result files")
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        tar.add(Path(job["output_dir"]), arcname=job_id)
    tag = "-SIMULATED" if job["simulated"] else ""
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/gzip",
                             headers={"Content-Disposition": f'attachment; filename="{job_id}{tag}.tar.gz"'})


@router.get("/{job_id}/share")
def share(job_id: str, lab: LabDep, user: User) -> dict:
    """The run checked before it is shared: each file against its checksum, each number counted again from the audit
    log with the entries behind it, and what the result does not say. `problems` is empty if it can be exported."""
    try:
        return lab.jobs.share_review(job_id)
    except JobError as e:
        raise _err(e) from None


@router.get("/{job_id}/pulses")
def pulses(job_id: str, lab: LabDep, user: User) -> dict:
    """Every pulse the run asked for, in order, with what became of it, and the limits in force. The first 20,000;
    `total` is how many there were."""
    try:
        return lab.jobs.pulses(job_id)
    except JobError as e:
        raise _err(e) from None


@router.get("/{job_id}/crate")
def crate(job_id: str, lab: LabDep, user: User, license: str | None = None, author: list[str] = Query(default=[])):
    """The run as an RO-Crate zip, as `cellenv export` writes it. `license` is the address of a licence; repeat
    `author` for each person, "Name" or "Name (ORCID iD)". Without them the crate says that nobody stated one."""
    work = Path(tempfile.mkdtemp(prefix="cellenv-crate-"))
    try:
        name = lab.jobs.export_crate(job_id, work / "run.crate.zip", license, author)
    except JobError as e:
        shutil.rmtree(work, ignore_errors=True)
        raise _err(e) from None
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
    return FileResponse(work / "run.crate.zip", media_type="application/zip", filename=name,
                        background=BackgroundTask(shutil.rmtree, work, ignore_errors=True))
