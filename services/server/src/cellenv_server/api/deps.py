import secrets
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from ..services.lab import Lab
from ..services.users import BOOTSTRAP, LOCAL, can


def get_lab(request: Request) -> Lab:
    return request.app.state.lab


def current_user(request: Request) -> dict:
    """Bearer token -> user. The bootstrap CELLENV_API_TOKEN acts as admin. With no token configured
    (loopback only, enforced by settings) requests without a token act as the local admin."""
    lab: Lab = request.app.state.lab
    sent = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
    boot = lab.settings.api_token.get_secret_value() if lab.settings.api_token else None
    if sent:
        if boot and secrets.compare_digest(sent, boot):
            return BOOTSTRAP
        user = lab.users.by_token(sent)
        if user:
            return user
        raise HTTPException(401, "unknown API token")
    if boot is None:
        return LOCAL
    raise HTTPException(401, "missing API token")


def require(action: str):
    def check(user: Annotated[dict, Depends(current_user)]) -> dict:
        if not can(user, action):
            raise HTTPException(403, f"role {user['role']} cannot {action}")
        return user
    return check


LabDep = Annotated[Lab, Depends(get_lab)]
User = Annotated[dict, Depends(current_user)]
