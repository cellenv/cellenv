"""Request bodies. Responses are the service dicts; their shapes are listed in docs/api.md and typed in
web/console/src/api/types.ts. Field names follow proto/v1 where one exists."""
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class JobRequest(BaseModel):
    template: str = Field(examples=["stim_response"])
    params: dict[str, Any] = Field(default_factory=dict)
    device: str | None = Field(None, description="device id or name; default: the built-in simulator")
    culture: str | None = Field(None, description="culture id or label; default: the device's first active culture")
    project: str | None = Field(None, description="project whose policy applies on top of the lab policy")


class CancelRequest(BaseModel):
    reason: str = ""


class PolicyProposal(BaseModel):
    scope: str = Field("lab", description="'lab' or 'project:<name>'")
    body: dict[str, Any] = Field(description="cellenv-envelope/1 policy")
    reason: str
    name: str | None = None


class Decision(BaseModel):
    note: str = ""


class CultureDescription(BaseModel):
    """What the culture is. Each is a name, an identifier, or "name (identifier)"."""
    species: str | None = Field(None, max_length=250, examples=["human", "NCBITaxon:9606"])
    cell_line: str | None = Field(None, max_length=250, examples=["KOLF2.1J (CVCL_B5P3)"])
    cell_type: str | None = Field(None, max_length=250, examples=["glutamatergic neuron"])


class CultureCreate(CultureDescription):
    label: str = Field(min_length=1, max_length=40)
    device: str
    plated_at: float | None = None
    notes: str | None = None


class CultureStatus(BaseModel):
    status: Literal["active", "resting", "degraded", "retired"]
    note: str = ""


class HoldRelease(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    note: str = Field(min_length=1, max_length=500, description="what was checked; kept in the audit log")


class DeviceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    kind: str = Field("cl1", description="cl1, sim, ...")


class DeviceUpdate(BaseModel):
    enabled: bool


class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    role: Literal["researcher", "approver", "operator", "admin"]
