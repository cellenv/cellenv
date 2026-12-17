from fastapi import APIRouter

from ...schemas import DeviceOut
from ..deps import Runs

router = APIRouter(prefix="/devices", tags=["devices"])


@router.get("", response_model=DeviceOut)
def devices(runs: Runs):
    return DeviceOut(backend=runs.settings.backend, available=runs.available_backends())
