import logging
import secrets
import uuid
from contextlib import asynccontextmanager
from importlib.resources import files
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import __version__
from .api import api_router
from .core.config import Settings, get_settings
from .core.logging import log, now_ms, request_id, setup_logging
from .services.runs import RunService

logger = logging.getLogger("mosa.http")
OPEN_PATHS = {"/api/v1/health", "/api/v1/ready"}   # probes never need a token


class ConsoleFiles(StaticFiles):
    """Static console with SPA fallback: unknown paths (e.g. /jobs/abc) return index.html."""

    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as e:
            if e.status_code != 404 or path.startswith("api/"):
                raise
            return await super().get_response("index.html", scope)


def _console_dir(settings: Settings) -> Path | None:
    if settings.console_dist:
        return settings.console_dist if settings.console_dist.is_dir() else None
    packaged = Path(str(files("mosa_server") / "static"))   # filled by `make package`
    return packaged if (packaged / "index.html").exists() else None


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    setup_logging(settings.log_level, settings.log_format)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.runs = RunService(settings)
        log(logger, logging.INFO, "server started", version=__version__, backend=settings.backend,
            data_dir=str(settings.data_dir.resolve()), auth=settings.api_token is not None)
        yield
        app.state.runs.shutdown()
        log(logger, logging.INFO, "server stopped")

    app = FastAPI(title="Mosa server", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,
                       allow_methods=["*"], allow_headers=["*"])

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        token = request_id.set(rid)
        start = now_ms()
        try:
            path = request.url.path
            if settings.api_token and path.startswith("/api/") and path not in OPEN_PATHS:
                sent = request.headers.get("authorization", "").removeprefix("Bearer ")
                if not secrets.compare_digest(sent, settings.api_token.get_secret_value()):
                    response = JSONResponse({"detail": "missing or wrong API token"}, status_code=401)
                    response.headers["x-request-id"] = rid
                    return response
            response = await call_next(request)
            response.headers["x-request-id"] = rid
            if path.startswith("/api/"):
                log(logger, logging.INFO, "request", method=request.method, path=path,
                    status=response.status_code, ms=round(now_ms() - start, 1))
            return response
        finally:
            request_id.reset(token)

    app.include_router(api_router)
    if (console := _console_dir(settings)) is not None:   # one process serves API + console
        app.mount("/", ConsoleFiles(directory=console, html=True), name="console")
    return app
