"""JSON logs, one object per line, and the access log.

Every line carries the request id or run id it belongs to, so CloudWatch can find all
lines for one request or one run. Never log tokens, uploads or resume text.
"""
import json
import logging
import logging.config
import os
import time
from contextvars import ContextVar
from datetime import datetime, timezone
from uuid import uuid4

request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
run_id: ContextVar[str | None] = ContextVar("run_id", default=None)

access = logging.getLogger("access")

# Attributes every LogRecord has; anything else came from extra={...}
_STANDARD = set(vars(logging.makeLogRecord({}))) | {"message", "asctime", "taskName",
                                                     "color_message"}  # uvicorn's terminal colors
QUIET_PATHS = {"/health", "/ready"}  # probed every few seconds: logged only when they fail


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key, var in (("request_id", request_id), ("run_id", run_id)):
            if value := var.get():
                entry[key] = value
        entry.update({k: v for k, v in vars(record).items() if k not in _STANDARD})
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, default=str)


def configure_logging() -> None:
    """All loggers, uvicorn's included, write JSON to stdout. Containers log to stdout."""
    logging.config.dictConfig({
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {"json": {"()": JsonFormatter}},
        "handlers": {"stdout": {"class": "logging.StreamHandler", "formatter": "json",
                                "stream": "ext://sys.stdout"}},
        "root": {"handlers": ["stdout"], "level": os.getenv("LOG_LEVEL", "INFO")},
        "loggers": {  # uvicorn set up its own text handlers before the app loaded
            "uvicorn": {"handlers": [], "propagate": True},
            "uvicorn.error": {"handlers": [], "propagate": True},
            "uvicorn.access": {"handlers": [], "propagate": False},  # replaced by RequestLog
        },
    })


class RequestLog:
    """ASGI middleware: gives each request an id (returned as X-Request-ID) and logs one
    line when it ends. Plain ASGI, so streamed responses (SSE) pass through untouched."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        rid = uuid4().hex  # ours, never the client's: a client could send anything
        token = request_id.set(rid)
        start, status = time.perf_counter(), 500  # 500 if the app fails before responding

        async def send_with_id(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"] = [*message.get("headers", []), (b"x-request-id", rid.encode())]
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            if not (scope["path"] in QUIET_PATHS and status < 400):
                access.info("request", extra={
                    "method": scope["method"], "path": scope["path"], "status": status,
                    "duration_ms": round((time.perf_counter() - start) * 1000),
                    "user": scope.get("state", {}).get("user"),  # set once the token passed
                })
            request_id.reset(token)
