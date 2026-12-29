from fastapi import APIRouter, Depends, HTTPException, Query

from cellenv.terms import CULTURE_FIELDS

from ...schemas import (
    CultureCreate,
    CultureDescription,
    CultureStatus,
    DeviceCreate,
    DeviceDeclaration,
    DeviceUpdate,
    HoldRelease,
    UserCreate,
)
from ...services.inventory import InventoryError
from ...services.jobs import JobError, array_at
from ..deps import LabDep, User, require

router = APIRouter(tags=["devices", "cultures"])


def _err(e: InventoryError) -> HTTPException:
    return HTTPException(e.status, str(e))


@router.get("/overview")
def overview(lab: LabDep, user: User) -> dict:
    """Dashboard: running, queue and wait, rejections today, devices, culture budgets, recent jobs."""
    return {**lab.jobs.overview(), "chain": lab.audit.verify()}


@router.get("/devices")
def devices(lab: LabDep, user: User) -> list[dict]:
    """Every device, with its queue and the validation record that still stands for it.

    `array` is where the sites sit, so a console can draw the array rather than assume an 8x8 grid; a device
    whose geometry nobody can place is answered with null and drawn as a list of channel numbers.

    A record is what lets a run onto a real device, so an operator should not have to search the run list
    to find out whether there is one, how old it is, or what it measured. A simulator is not gated on one
    and is answered with whatever record it has, which is none unless somebody validated it on purpose.
    """
    return [{**d, "queue": lab.jobs.queue_estimate(d["id"]), "validation": lab.jobs.validation_for(d),
             "array": array_at(d, lab.jobs.sim)}
            for d in lab.inventory.devices()]


@router.post("/devices", status_code=201)
def register_device(body: DeviceCreate, lab: LabDep, user: dict = Depends(require("device.manage"))) -> dict:
    """Register a device agent. The token is shown once: give it to the agent (CELLENV_AGENT_TOKEN)."""
    try:
        dev, token = lab.inventory.register_device(body.name, body.kind)
    except InventoryError as e:
        raise _err(e) from None
    return {**dev, "token": token}


@router.patch("/devices/{device_id}")
def update_device(device_id: str, body: DeviceUpdate, lab: LabDep, user: dict = Depends(require("device.manage"))) -> dict:
    try:
        return lab.inventory.set_enabled(device_id, body.enabled)
    except InventoryError as e:
        raise _err(e) from None


@router.put("/devices/{device_id}/declaration")
def declare_device(device_id: str, body: DeviceDeclaration, lab: LabDep,
                   user: dict = Depends(require("device.manage"))) -> dict:
    """What the lab says this device is. A validation is measured against this, never against a submission."""
    try:
        return lab.inventory.set_declared(device_id, body.declared)
    except InventoryError as e:
        raise _err(e) from None


@router.get("/cultures")
def cultures(lab: LabDep, user: User, device: str | None = None, include_retired: bool = False) -> list[dict]:
    out = []
    ov = {c["id"]: c["budget"] for c in lab.jobs.overview()["cultures"]}
    for c in lab.inventory.cultures(device, include_retired):
        out.append({**c, "budget": ov.get(c["id"]), "history": lab.inventory.health_history(c["id"], 14),
                    "holds": lab.inventory.holds(c["id"])})
    return out


@router.get("/cultures/{culture_id}/timeline")
def culture_timeline(culture_id: str, lab: LabDep, user: User, days: int = Query(14, ge=1, le=90)) -> dict:
    """A culture day by day (UTC): charge the daily budget counted, the cap in force, health, and the runs."""
    try:
        return lab.jobs.timeline(culture_id, days)
    except JobError as e:
        raise HTTPException(e.status, str(e)) from None


@router.post("/cultures", status_code=201)
def add_culture(body: CultureCreate, lab: LabDep, user: dict = Depends(require("culture.manage"))) -> dict:
    try:
        return lab.inventory.add_culture(body.label, body.device, body.plated_at, body.notes,
                                         body.model_dump(include=set(CULTURE_FIELDS)))
    except InventoryError as e:
        raise _err(e) from None


@router.patch("/cultures/{culture_id}")
def set_culture_status(culture_id: str, body: CultureStatus, lab: LabDep,
                       user: dict = Depends(require("culture.manage"))) -> dict:
    try:
        return lab.inventory.set_status(culture_id, body.status, user, body.note)
    except InventoryError as e:
        raise _err(e) from None


@router.put("/cultures/{culture_id}/description")
def describe_culture(culture_id: str, body: CultureDescription, lab: LabDep,
                     user: dict = Depends(require("culture.manage"))) -> dict:
    """Replace the species, cell line and cell type. They are recorded with each run and limit nothing."""
    try:
        return lab.inventory.describe(culture_id, body.model_dump(), user)
    except InventoryError as e:
        raise _err(e) from None


@router.post("/cultures/{culture_id}/holds/{template}:release")
def release_template(culture_id: str, template: str, body: HoldRelease, lab: LabDep,
                     user: dict = Depends(require("culture.manage"))) -> dict:
    """Let a template run on this culture again, after a run of it left the culture much less active."""
    try:
        return lab.inventory.release(culture_id, template, user, body.note)
    except InventoryError as e:
        raise _err(e) from None


@router.get("/users")
def users(lab: LabDep, user: dict = Depends(require("user.manage"))) -> list[dict]:
    return lab.users.list()


@router.post("/users", status_code=201)
def add_user(body: UserCreate, lab: LabDep, user: dict = Depends(require("user.manage"))) -> dict:
    u, token = lab.users.create(body.name, body.role)
    return {**u, "token": token}
