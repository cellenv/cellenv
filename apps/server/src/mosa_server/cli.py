import uvicorn

from .core.config import get_settings


def main() -> None:
    s = get_settings()   # fails fast on bad config (e.g. exposed host without MOSA_API_TOKEN)
    uvicorn.run("mosa_server.main:create_app", factory=True, host=s.host, port=s.port,
                log_config=None, timeout_graceful_shutdown=30)
