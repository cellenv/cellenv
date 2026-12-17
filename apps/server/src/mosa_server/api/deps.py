from typing import Annotated

from fastapi import Depends, Request

from ..services.runs import RunService


def get_runs(request: Request) -> RunService:
    return request.app.state.runs


Runs = Annotated[RunService, Depends(get_runs)]
