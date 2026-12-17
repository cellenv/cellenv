from fastapi import APIRouter, Response, status

from ... import __version__
from ...schemas import Health, Readiness
from ..deps import Runs

router = APIRouter(tags=["health"])


@router.get("/health", response_model=Health)
def health(runs: Runs) -> Health:
    """Liveness: the process is up. Restart it if this fails."""
    return Health(version=__version__, backend=runs.settings.backend)


@router.get("/ready", response_model=Readiness)
def ready(runs: Runs, response: Response) -> Readiness:
    """Readiness: database, worker and data folder all usable. Send no traffic while 503."""
    checks = runs.readiness()
    ok = all(checks.values())
    if not ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return Readiness(ready=ok, checks=checks, schema_version=runs.store.schema_version)
