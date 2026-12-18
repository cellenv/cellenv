from fastapi import APIRouter
from fastapi.responses import JSONResponse

from ... import __version__
from ..deps import LabDep, User

router = APIRouter(tags=["health"])


@router.get("/health")
def health(lab: LabDep) -> dict:
    """Liveness: the process answers. No token needed."""
    return {"status": "ok", "version": __version__, "lab": lab.settings.lab_name}


@router.get("/ready")
def ready(lab: LabDep):
    """Readiness: database, data folder and a lab policy are in place. No token needed."""
    r = lab.ready()
    return JSONResponse(r, status_code=200 if r["ok"] else 503)


@router.get("/me")
def me(user: User, lab: LabDep) -> dict:
    from ...services.users import PERMISSIONS
    return {**user, "can": sorted(a for a, roles in PERMISSIONS.items() if user["role"] in roles),
            "lab": lab.settings.lab_name}
