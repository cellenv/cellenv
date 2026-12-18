"""Structured logs: one JSON object per line on stderr, so any collector (journald, Docker, Loki,
CloudWatch) can ingest them without parsing. Each HTTP request gets an id, echoed in X-Request-ID."""
import contextvars
import json
import logging
import sys
import time

request_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("request_id", default=None)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out = {"ts": round(record.created, 3), "level": record.levelname, "logger": record.name,
               "msg": record.getMessage()}
        if rid := request_id.get():
            out["request_id"] = rid
        for key, value in getattr(record, "extra_fields", {}).items():
            out[key] = value
        if record.exc_info:
            out["exc"] = self.formatException(record.exc_info)
        return json.dumps(out, ensure_ascii=False)


class TextFormatter(logging.Formatter):
    """For a terminal: the same fields as JSON, as key=value after the message."""
    def __init__(self) -> None:
        super().__init__("%(asctime)s %(levelname)s %(name)s %(message)s")

    def format(self, record: logging.LogRecord) -> str:
        line = super().format(record)
        fields = dict(getattr(record, "extra_fields", {}))
        if rid := request_id.get():
            fields["request_id"] = rid
        return line + "".join(f" {k}={v}" for k, v in fields.items())


def setup_logging(level: str, fmt: str) -> None:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JsonFormatter() if fmt == "json" else TextFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    logging.getLogger("uvicorn.access").disabled = True   # replaced by our access log below


def log(logger: logging.Logger, level: int, msg: str, **fields) -> None:
    logger.log(level, msg, extra={"extra_fields": fields})


def now_ms() -> float:
    return time.perf_counter() * 1000
