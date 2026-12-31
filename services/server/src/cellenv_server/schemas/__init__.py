"""Request bodies. Responses are the service dicts; their shapes are listed in docs/api.md and typed in
web/console/src/api/types.ts. Field names follow proto/v1 where one exists."""
import datetime as dt
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class JobRequest(BaseModel):
    template: str = Field(examples=["stim_response"],
                          description="with `study`, it has to be the template that study registered")
    params: dict[str, Any] = Field(default_factory=dict)
    device: str | None = Field(None, description="device id or name; default: the built-in simulator")
    culture: str | None = Field(None, description="culture id or label; default: the device's first active culture")
    project: str | None = Field(None, description="project whose policy applies on top of the lab policy")
    study: str | None = Field(None, description="run this under a preregistered study; the server gives it an arm")
    arm: str | None = Field(None, description="only with `study`, and only to repeat a run of an arm already given")
    film: dict[str, Any] | None = Field(
        None, description="the holes of a film, in place of channel numbers: the server works out which "
                          "electrode each hole sits on from the device's own coordinates")
    placement: dict[str, Any] | None = Field(
        None, description="where the film was laid: position in micrometres, angle, holes moved on their "
                          "own, and the sites a client worked out, which the server checks against its own")


class StudyArm(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=40, examples=["control", "stim"])
    params: dict[str, Any] = Field(default_factory=dict,
                                   description="what this arm changes; a control arm usually changes nothing")
    planned_n: int = Field(ge=1, le=10000, description="how many completed runs this arm plans for")


class StudyApproval(BaseModel):
    """The ethics approval a study runs under: who gave it, under which number, and until when.

    It is part of what registration fixes, so the number cannot be put on afterwards or quietly changed,
    and a lab that publishes a dataset can say which approval the work was carried out under."""
    model_config = ConfigDict(str_strip_whitespace=True)
    authority: str = Field(min_length=1, max_length=120, examples=["University of Seoul IRB"],
                           description="the board or committee that gave the approval")
    protocol_id: str = Field(min_length=1, max_length=64, examples=["UOS-2026-117"],
                             description="the approval (IRB) number, as the board writes it")
    approved_on: dt.date = Field(description="the day the approval was given (YYYY-MM-DD)")
    expires_on: dt.date | None = Field(None, description="the last day it covers; left out where it does not expire")
    scope_note: str | None = Field(None, max_length=500, description="what the approval covers, in the board's words")


class StudyCreate(BaseModel):
    """Registered before the first run, and never changed afterwards."""
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=120)
    question: str = Field(min_length=1, max_length=2000)
    hypothesis: str = Field(min_length=1, max_length=2000)
    template: str = Field(examples=["stim_response"])
    params: dict[str, Any] = Field(default_factory=dict, description="the parameters the protocol fixes for every arm")
    film: dict[str, Any] | None = Field(
        None, description="the film the protocol fixes, in place of channel numbers: the holes' roles and "
                          "positions in micrometres. A study registered with a film runs on a device with "
                          "another array, which a study registered with channel numbers cannot")
    arms: list[StudyArm] = Field(min_length=2, max_length=20)
    control: str | None = Field(None, description="the name of the arm the others are compared against")
    approval: StudyApproval | None = Field(None, description="the ethics approval this study runs under")
    notes: str | None = Field(None, max_length=4000)


class StudyClose(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    note: str = Field(min_length=1, max_length=500, description="why it is closed; kept in the audit log")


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


class DeviceDeclaration(BaseModel):
    """The spec the lab declares for a device. `null` withdraws it."""
    declared: dict | None = Field(None, description="DeviceSpec.as_dict() plus `layout`, or null")


class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    role: Literal["researcher", "approver", "operator", "admin"]
