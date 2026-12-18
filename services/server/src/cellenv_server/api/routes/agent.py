"""Device agent endpoints (proto/v1). Authenticated with the device token, not a user token."""
from fastapi import APIRouter, HTTPException, Request, WebSocket

from ...services.jobs import JobError
from ..deps import LabDep

router = APIRouter(prefix="/agent/v1", tags=["agent"])


@router.websocket("/connect")
async def connect(ws: WebSocket):
    await ws.app.state.lab.agents.serve(ws)


@router.put("/runs/{run_id}/bundle", status_code=204)
async def upload(run_id: str, request: Request, lab: LabDep) -> None:
    token = request.headers.get("authorization", "").removeprefix("Bearer ")
    device = lab.inventory.device_by_token(token) if token else None
    if device is None:
        raise HTTPException(401, "unknown device token")
    data = await request.body()
    try:
        lab.jobs.receive_bundle(device["id"], run_id, data)
    except JobError as e:
        raise HTTPException(e.status, str(e)) from None
