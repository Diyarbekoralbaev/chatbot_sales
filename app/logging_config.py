"""Structured logging setup.

All logs go to stdout as key=value pairs, e.g.:

    2026-04-09 21:15:03 INFO     amocrm.chat.send ok lead_id=62738225 chat_id=abc...

Usage:
    from app.logging_config import configure_logging
    configure_logging("INFO")

The formatter appends any `extra={...}` dict fields as `key=value` tokens
after the message, so call sites look like:

    logger.info("amocrm.chat.send ok", extra={"lead_id": lead_id, "chat_id": chat_id})
"""

from __future__ import annotations

import logging
import sys
from typing import Any

_RESERVED_LOG_FIELDS = {
    "name",
    "msg",
    "args",
    "levelname",
    "levelno",
    "pathname",
    "filename",
    "module",
    "exc_info",
    "exc_text",
    "stack_info",
    "lineno",
    "funcName",
    "created",
    "msecs",
    "relativeCreated",
    "thread",
    "threadName",
    "processName",
    "process",
    "message",
    "asctime",
    "taskName",
}


class KeyValueFormatter(logging.Formatter):
    """Format log records as `timestamp LEVEL logger message key=value ...`.

    Any extra fields passed via ``logger.info("msg", extra={"k": "v"})`` are
    appended to the output for grep-friendly structured logs.
    """

    default_fmt = "%(asctime)s %(levelname)-8s %(name)s %(message)s"
    default_datefmt = "%Y-%m-%d %H:%M:%S"

    def __init__(self) -> None:
        super().__init__(fmt=self.default_fmt, datefmt=self.default_datefmt)

    def format(self, record: logging.LogRecord) -> str:
        base = super().format(record)
        extras: dict[str, Any] = {
            k: v for k, v in record.__dict__.items() if k not in _RESERVED_LOG_FIELDS
        }
        if not extras:
            return base
        kv = " ".join(f"{k}={_format_value(v)}" for k, v in extras.items())
        return f"{base} {kv}"


def _format_value(v: Any) -> str:
    """Serialize a value for key=value output, quoting strings with spaces."""
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    s = str(v)
    if " " in s or "=" in s or '"' in s:
        return '"' + s.replace('"', '\\"') + '"'
    return s


def configure_logging(level: str = "INFO") -> None:
    """Install the structured formatter on the root logger.

    Idempotent — safe to call multiple times.
    """
    root = logging.getLogger()
    root.setLevel(level.upper())

    for handler in list(root.handlers):
        root.removeHandler(handler)

    handler = logging.StreamHandler(stream=sys.stdout)
    handler.setFormatter(KeyValueFormatter())
    root.addHandler(handler)

    # Quiet down noisy third-party loggers
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
