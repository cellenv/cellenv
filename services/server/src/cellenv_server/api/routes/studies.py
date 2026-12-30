import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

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
        return lab.studies.register(user, body.model_dump(mode="json"), tpl.version)
    except StudyError as e:
        raise _err(e) from None


def _config_errors(tpl, body: StudyCreate) -> list[str]:
    """Each arm has to be a run the template would accept, so a study cannot register runs that
    could never pass preflight."""
    from pydantic import ValidationError

    from cellenv.film import FilmError, film_from_dict

    from ...services.jobs import film_fits
    errors = []
    # A study cannot be edited once it is registered, so a film that cannot be read has to be caught here.
    # Left to the first run, it would be a server error on a study nobody can fix.
    if body.film is not None:
        try:
            film = film_from_dict(body.film)
        except FilmError as e:
            return [f"film: {e}"]
        props = tpl.Config.model_json_schema().get("properties", {})
        strangers = sorted({h.param for h in film.holes} - set(props))
        if strangers:
            return [f"film: {body.template} has no parameter called {', '.join(strangers)}"]
        # Everything a run would be refused for is refused here instead: a hole that stimulates a parameter
        # the template listens to, or more holes than the parameter takes. A study registers a protocol for
        # others to run, and one whose film cannot be laid is a protocol that refuses every run under it.
        try:
            film_fits(body.template, film)
        except FilmError as e:
            return [f"film: {e}"]
    # A study that registers a film registers no channel numbers -- they are worked out from where the
    # holes land on the device a run is given. The schema still wants them, so the holes stand in for the
    # check: how many a parameter gets is what the film decides, and the numbers themselves are nobody's
    # to register. Channel 0 is as good a stand-in as any, and nothing here is kept.
    holes: dict[str, int] = {}
    for hole in (body.film or {}).get("holes") or []:
        if isinstance(hole, dict) and isinstance(hole.get("param"), str):
            holes[hole["param"]] = holes.get(hole["param"], 0) + 1
    props = tpl.Config.model_json_schema().get("properties", {})
    stand_in = {}
    for param, n in holes.items():
        spec = props.get(param) or {}
        array = spec.get("type") == "array" or any(a.get("type") == "array" for a in spec.get("anyOf", []))
        stand_in[param] = [0] * n if array else 0     # a parameter that takes one channel gets one
    for arm in body.arms:
        try:
            tpl.Config(**{**stand_in, **body.params, **arm.params})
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


@router.get("/{study_id}/lake")
def lake(study_id: str, lab: LabDep, user: User, format: str = Query("parquet", pattern="^(parquet|csv)$")):
    """The finished runs of this study as one zip of tables: `runs`, `trials` and `channels`, with the
    registration in `study.json`. Parquet needs pyarrow on the server; `format=csv` has the same columns."""
    work = Path(tempfile.mkdtemp(prefix="cellenv-lake-"))
    try:
        lab.studies.export_lake(study_id, work / "lake", fmt=format)
        shutil.make_archive(str(work / "lake"), "zip", root_dir=work / "lake")
    except StudyError as e:
        shutil.rmtree(work, ignore_errors=True)
        raise _err(e) from None
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
    return FileResponse(work / "lake.zip", media_type="application/zip", filename=f"{study_id}-lake.zip",
                        background=BackgroundTask(shutil.rmtree, work, ignore_errors=True))


@router.get("/{study_id}/analysis")
def analysis(study_id: str, lab: LabDep, user: User,
             response: str = Query("mean_evoked_spikes_per_trial", max_length=64),
             covariate: list[str] = Query(default=[])) -> dict:
    """The arms compared over this study's finished runs: a linear model with the culture as a random
    effect, so runs that share a culture are not counted as separate cultures. Each arm's estimate, each
    difference from the control arm with its interval, and the notes the fit could not keep quiet about."""
    try:
        return lab.studies.analysis(study_id, response=response, covariates=tuple(covariate[:4]))
    except StudyError as e:
        raise _err(e) from None


@router.post("/{study_id}:close")
def close(study_id: str, body: StudyClose, lab: LabDep, user: User) -> dict:
    """Close it to new runs. What was registered and what ran stays readable."""
    try:
        return lab.studies.close(user, study_id, body.note)
    except StudyError as e:
        raise _err(e) from None
