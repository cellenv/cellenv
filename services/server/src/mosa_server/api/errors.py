"""One error shape for every API response, research and product alike:

    {"detail": {"code": "NOT_FOUND", "message": "no such job", ...extra}}

Routes may raise HTTPException with a plain string or a dict; a dict's own "code" wins
(e.g. SAFETY_ENVELOPE, QUOTA_EXCEEDED). Clients read detail.code to branch and detail.message to show."""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

BY_STATUS = {400: "BAD_REQUEST", 401: "UNAUTHENTICATED", 402: "QUOTA_EXCEEDED", 403: "FORBIDDEN", 404: "NOT_FOUND",
             409: "CONFLICT", 413: "TOO_LARGE", 422: "SPEC_INVALID", 429: "RATE_LIMITED", 503: "UNAVAILABLE"}


def body(status: int, detail) -> dict:
    if isinstance(detail, dict):
        out = dict(detail)
        out.setdefault("message", str(detail.get("message", "")))
    else:
        out = {"message": str(detail)}
    out.setdefault("code", BY_STATUS.get(status, "ERROR" if status < 500 else "INTERNAL"))
    return {"detail": out}


def install(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def _http(_: Request, e: HTTPException):
        return JSONResponse(body(e.status_code, e.detail), status_code=e.status_code, headers=e.headers)

    @app.exception_handler(RequestValidationError)
    async def _invalid(_: Request, e: RequestValidationError):
        errs = [{"loc": list(x.get("loc", [])), "msg": x.get("msg")} for x in e.errors()]
        first = errs[0] if errs else {"loc": [], "msg": "invalid request"}
        return JSONResponse(body(422, {"code": "SPEC_INVALID", "message": f"{'.'.join(map(str, first['loc']))}: {first['msg']}",
                                        "errors": errs}), status_code=422)
