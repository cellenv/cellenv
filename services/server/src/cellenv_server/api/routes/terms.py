from fastapi import APIRouter

from cellenv.terms import definition, terms

from ..deps import User

router = APIRouter(tags=["terms"])


@router.get("/terms")
def list_terms(user: User) -> dict:
    """The vocabulary of `cellenv terms --json`, with the definition of each concept filled in."""
    t = terms()
    return {**t, "concepts": {k: {**c, "definition": definition(k)} for k, c in t["concepts"].items()}}
