from fastapi import APIRouter

from ...schemas import PolicyOut
from ..deps import Runs

router = APIRouter(prefix="/policy", tags=["policy"])


@router.get("", response_model=PolicyOut)
def active_policy(runs: Runs):
    return runs.policy_info()
