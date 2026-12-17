from fastapi import APIRouter, HTTPException

from ...schemas import AuditCheck
from ...services.runs import UnknownJob
from ..deps import Runs

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("/{job_id}/verify", response_model=AuditCheck)
def verify(job_id: str, runs: Runs):
    try:
        return runs.audit(job_id)
    except UnknownJob:
        raise HTTPException(404, f"no audit log for job {job_id!r}")
