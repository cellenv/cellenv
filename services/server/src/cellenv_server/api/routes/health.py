from fastapi import APIRouter
from fastapi.responses import JSONResponse

from cellenv_protocol import gateway_key_id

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


@router.get("/environment")
def environment(user: User, lab: LabDep) -> dict:
    """What software this gateway is running, as one digest and the components behind it.

    The question a lab is asked when a run has to be defended months later is which software enforced the
    limits. A run records that digest; this is how you ask the gateway what it answers today, so the two
    can be compared without logging into the machine. Behind a token: the component list says what is
    installed, which is more than a liveness probe should give away.
    """
    from cellenv import provenance
    env = provenance.environment()
    return {**env, "lab": lab.settings.lab_name, "server_version": __version__,
            "max_stop_s": lab.settings.max_stop_s,          # the longest a stop may take on this gateway
            # How far a hole may sit from its electrode here. A screen that drew its own limit would say a
            # film is fine and then watch the submission refused, or the other way about.
            "film_error_um": lab.settings.film_error_um,
            "gateway_key_id": gateway_key_id(k) if (k := lab.settings.gateway_key_bytes) else None,
            "devices": lab.inventory.environments()}


@router.get("/me")
def me(user: User, lab: LabDep) -> dict:
    from ...services.users import PERMISSIONS
    return {**user, "can": sorted(a for a, roles in PERMISSIONS.items() if user["role"] in roles),
            "lab": lab.settings.lab_name}
