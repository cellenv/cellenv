"""API models. The console's TypeScript types mirror these (apps/console/src/api/types.ts)."""
from typing import Any, Literal

from pydantic import BaseModel

JobStateName = Literal["QUEUED", "RUNNING", "COMPLETED", "REJECTED", "FAILED"]


class Health(BaseModel):
    status: Literal["ok"] = "ok"
    version: str
    backend: str


class Readiness(BaseModel):
    ready: bool
    checks: dict[str, bool]
    schema_version: int


class TemplateInfo(BaseModel):
    id: str
    version: str


class TemplateSchema(TemplateInfo):
    params: dict[str, Any]
    envelope: dict[str, Any]


class JobCreate(BaseModel):
    template: str
    params: dict[str, Any] = {}


class JobOut(BaseModel):
    id: str
    template: str
    params: dict[str, Any]
    state: JobStateName
    error: str | None = None
    output_dir: str | None = None
    summary: dict[str, Any] | None = None


class AuditCheck(BaseModel):
    job_id: str
    entries: int
    intact: bool
    first_bad_seq: int | None = None


class PolicyOut(BaseModel):
    source: str                     # file path, or "template-only"
    policy: dict[str, Any] | None


class DeviceOut(BaseModel):
    backend: str
    available: list[str]
