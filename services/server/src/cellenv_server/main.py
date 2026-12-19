import asyncio
import logging
import uuid
from contextlib import asynccontextmanager
from importlib.resources import files
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import __version__
from .api import agent_router, api_router
from .api.errors import install as install_errors
from .core.config import Settings, get_settings
from .core.logging import log, now_ms, request_id, setup_logging
from .services.lab import Lab

logger = logging.getLogger("cellenv.http")


class ConsoleFiles(StaticFiles):
    """Static console with SPA fallback: unknown paths (e.g. /jobs/abc) return index.html."""

    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as e:
            if e.status_code != 404 or path.startswith(("api/", "agent/")):
                raise
            return await super().get_response("index.html", scope)


def _console_dir(settings: Settings) -> Path | None:
    if settings.console_dist:
        return settings.console_dist if settings.console_dist.is_dir() else None
    packaged = Path(str(files("cellenv_server") / "static"))   # filled by `make package`
    return packaged if (packaged / "index.html").exists() else None


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    setup_logging(settings.log_level, settings.log_format)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        lab = Lab(settings)
        loop = asyncio.get_running_loop()
        lab.jobs.bus.loop = loop
        lab.agents.loop = loop
        app.state.lab = lab
        scheduler = asyncio.create_task(lab.jobs.scheduler())
        log(logger, logging.INFO, "server started", version=__version__, lab=settings.lab_name,
            data_dir=str(settings.data_dir.resolve()), auth=settings.api_token is not None,
            schema=lab.db.schema_version)
        yield
        scheduler.cancel()
        await asyncio.to_thread(lab.close)          # running in-process jobs stop at the next boundary
        log(logger, logging.INFO, "server stopped")

    app = FastAPI(title="Cellenv server", version=__version__, lifespan=lifespan)
    install_errors(app)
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
            response = await call_next(request)
            response.headers["x-request-id"] = rid
            if path.startswith("/api/"):
                log(logger, logging.INFO, "request", method=request.method, path=path,
                    status=response.status_code, ms=round(now_ms() - start, 1))
            return response
        finally:
            request_id.reset(token)

    app.include_router(api_router)
    app.include_router(agent_router)
    if (console := _console_dir(settings)) is not None:   # one process serves API + console
        app.mount("/", ConsoleFiles(directory=console, html=True), name="console")
    return app
