from fastapi import APIRouter, HTTPException, Query

from cellenv.templates import REGISTRY

from ...schemas import StudyClose, StudyCreate
from ...services.studies import StudyError
from ..deps import LabDep, User

router = APIRouter(prefix="/studies", tags=["studies"])


def _err(e: StudyError) -> HTTPException:
    return HTTPException(e.status, {"message": str(e), **({"code": e.code} if e.code else {})})


@router.get("")
def list_studies(lab: LabDep, user: User, status: str | None = None) -> list[dict]:
    """Every study with what each arm has been given and finished."""
    return lab.studies.list(status)


@router.post("", status_code=201)
def register(body: StudyCreate, lab: LabDep, user: User) -> dict:
    """Register a study before its first run. The template version in force is fixed into the digest,
    and nothing in the study changes afterwards."""
    tpl = REGISTRY.get(body.template)
    if tpl is None:
        raise HTTPException(404, {"message": f"unknown template {body.template!r}", "templates": sorted(REGISTRY)})
    try:
        cfg_errors = _config_errors(tpl, body)
        if cfg_errors:
            raise HTTPException(422, {"message": "; ".join(cfg_errors), "code": "SPEC_INVALID"})
        return lab.studies.register(user, body.model_dump(), tpl.version)
    except StudyError as e:
        raise _err(e) from None


def _config_errors(tpl, body: StudyCreate) -> list[str]:
    """Each arm has to be a run the template would accept, so a study cannot register runs that
    could never pass preflight."""
    from pydantic import ValidationError
    errors = []
    for arm in body.arms:
        try:
            tpl.Config(**{**body.params, **arm.params})
        except ValidationError as e:
            errors += [f"arm {arm.name}: {'.'.join(str(x) for x in err['loc']) or 'params'}: {err['msg']}"
                       for err in e.errors()]
    return errors


@router.get("/{study_id}")
def get_study(study_id: str, lab: LabDep, user: User, limit: int = Query(100, le=500)) -> dict:
    try:
        return {**lab.studies.view(study_id), "runs": lab.studies.runs(study_id, limit)}
    except StudyError as e:
        raise _err(e) from None


@router.post("/{study_id}:close")
def close(study_id: str, body: StudyClose, lab: LabDep, user: User) -> dict:
    """Close it to new runs. What was registered and what ran stays readable."""
    try:
        return lab.studies.close(user, study_id, body.note)
    except StudyError as e:
        raise _err(e) from None
