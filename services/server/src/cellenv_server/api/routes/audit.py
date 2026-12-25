import csv
import io
import time

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from ..deps import LabDep, User

router = APIRouter(prefix="/audit", tags=["audit"])

PERIODS = {"today": 86400, "7d": 7 * 86400, "30d": 30 * 86400}


@router.get("")
def list_audit(lab: LabDep, user: User, q: str | None = None, decision: str | None = None, code: str | None = None,
               stage: str | None = None, period: str | None = None, job: str | None = None,
               limit: int = Query(50, le=500), offset: int = 0) -> dict:
    since = time.time() - PERIODS[period] if period in PERIODS else None
    total, rows = lab.audit.query(q=q, decision=decision, code=code, stage=stage, since=since, job_id=job,
                                  limit=limit, offset=offset)
    return {"total": total, "items": rows}


@router.get("/verify")
def verify(lab: LabDep, user: User) -> dict:
    """Re-check the whole lab chain: every entry links to the previous one (and is signed, with a key)."""
    return lab.audit.verify()


@router.get("/jobs/{job_id}/verify")
def verify_job(job_id: str, lab: LabDep, user: User) -> dict:
    """Re-check one run's per-pulse chain (audit.jsonl in its result folder)."""
    r = lab.jobs.verify_job_chain(job_id)
    if r is None:
        raise HTTPException(404, "no per-pulse audit for this job")
    return r


@router.get("/export.csv")
def export(lab: LabDep, user: User):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["seq", "time", "stage", "job", "culture", "decision", "code", "message", "hash", "prev", "sig", "key_id"])
    for e in lab.audit.entries():
        w.writerow([e["seq"], time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(e["ts"])), e["stage"], e["job_id"] or "",
                    e["culture_id"] or "", e["decision"], e["code"] or "", e["message"], e["hash"], e["prev"], e.get("sig") or "",
                    e.get("key_id") or ""])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="cellenv-audit.csv"'})
