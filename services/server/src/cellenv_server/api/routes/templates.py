from fastapi import APIRouter, HTTPException

from cellenv.templates import REGISTRY

router = APIRouter(prefix="/templates", tags=["templates"])


@router.get("")
def list_templates() -> list[dict]:
    """Catalog: description, version, default duration, channel needs, parameter schema, envelope."""
    return [{**t.info(), **t.schema()} for t in REGISTRY.values()]


@router.get("/{template_id}")
def get_template(template_id: str) -> dict:
    t = REGISTRY.get(template_id)
    if t is None:
        raise HTTPException(404, f"unknown template {template_id!r}")
    return {**t.info(), **t.schema()}
