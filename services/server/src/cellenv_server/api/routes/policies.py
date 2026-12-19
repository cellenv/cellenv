from fastapi import APIRouter, HTTPException

from cellenv.templates import REGISTRY

from ...schemas import Decision, PolicyProposal
from ...services.policies import LAB, PolicyError
from ..deps import LabDep, User

router = APIRouter(prefix="/policies", tags=["policies"])


def _err(e: PolicyError) -> HTTPException:
    return HTTPException(e.status, str(e))


@router.get("")
def list_policies(lab: LabDep, user: User, scope: str | None = None) -> dict:
    return {"items": lab.policies.list(scope), "active_lab": lab.policies.active(LAB),
            "projects": lab.policies.projects()}


@router.get("/stack")
def policy_stack(lab: LabDep, user: User, device: str | None = None, project: str | None = None,
                 template: str | None = None, culture: str | None = None) -> dict:
    """Each item's value per layer (device, lab, project, template), the value in force and its source."""
    dev = lab.inventory.device(device or "sim-01")
    if dev is None:
        raise HTTPException(404, "no such device")
    tpl = REGISTRY.get(template) if template else None
    health = None
    if culture:
        c = lab.inventory.culture(culture)
        health = c["health"] if c and c["health"] is not None else None
    try:
        return lab.policies.stack_view(dev, project, tpl, health)
    except PolicyError as e:
        raise _err(e) from None


@router.post("", status_code=201)
def propose(body: PolicyProposal, lab: LabDep, user: User) -> dict:
    """Propose a new version. It applies only after a second person approves it."""
    try:
        return lab.policies.propose(user, body.scope, body.body, body.reason, body.name)
    except PolicyError as e:
        raise _err(e) from None


@router.get("/{policy_id}")
def get_policy(policy_id: str, lab: LabDep, user: User) -> dict:
    try:
        return lab.policies.diff(policy_id)
    except PolicyError as e:
        raise _err(e) from None


@router.post("/{policy_id}:approve")
def approve(policy_id: str, body: Decision, lab: LabDep, user: User) -> dict:
    try:
        return lab.policies.decide(user, policy_id, True, body.note)
    except PolicyError as e:
        raise _err(e) from None


@router.post("/{policy_id}:reject")
def reject(policy_id: str, body: Decision, lab: LabDep, user: User) -> dict:
    try:
        return lab.policies.decide(user, policy_id, False, body.note)
    except PolicyError as e:
        raise _err(e) from None
