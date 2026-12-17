from typing import Any

from fastapi import APIRouter, HTTPException, status

from ...schemas import JobCreate, JobOut
from ...services.runs import UnknownJob, UnknownTemplate
from ..deps import Runs

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.post("", response_model=JobOut, status_code=status.HTTP_201_CREATED)
def submit_job(body: JobCreate, runs: Runs):
    """Submit a job. A job rejected by the schema or the safety preflight is still returned
    (state REJECTED, with the reason in `error`) so the console can show why."""
    try:
        return runs.submit(body.template, body.params)
    except UnknownTemplate:
        raise HTTPException(404, f"no template {body.template!r}")


@router.get("", response_model=list[JobOut])
def list_jobs(runs: Runs):
    return runs.list_jobs()


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: str, runs: Runs):
    try:
        return runs.get_job(job_id)
    except UnknownJob:
        raise HTTPException(404, f"no job {job_id!r}")


@router.get("/{job_id}/manifest")
def get_manifest(job_id: str, runs: Runs) -> dict[str, Any]:
    try:
        return runs.manifest(job_id)
    except UnknownJob:
        raise HTTPException(404, f"no result for job {job_id!r}")
