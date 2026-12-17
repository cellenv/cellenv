from fastapi import APIRouter, HTTPException

from ...schemas import TemplateInfo, TemplateSchema
from ...services.runs import UnknownTemplate
from ..deps import Runs

router = APIRouter(prefix="/templates", tags=["templates"])


@router.get("", response_model=list[TemplateInfo])
def list_templates(runs: Runs):
    return runs.templates()


@router.get("/{template_id}", response_model=TemplateSchema)
def get_template(template_id: str, runs: Runs):
    try:
        return runs.template(template_id)
    except UnknownTemplate:
        raise HTTPException(404, f"no template {template_id!r}")
