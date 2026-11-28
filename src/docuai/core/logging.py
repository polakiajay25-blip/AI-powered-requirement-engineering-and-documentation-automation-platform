"""Logging configuration (plain-text or JSON) for every DocuAI entrypoint.

Modules obtain loggers with :func:`get_logger` at import time without side effects;
entrypoints call :func:`configure_logging` exactly once at startup.
"""

from __future__ import annotations

import json
import logging
import sys
import threading
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from docuai.config.settings import Settings

ROOT_LOGGER_NAME = "docuai"
_STANDARD_RECORD_ATTRS = frozenset(vars(logging.makeLogRecord({})).keys()) | {"message", "asctime"}

_lock = threading.Lock()
_configured = False


class JsonFormatter(logging.Formatter):
    """Single-line JSON log formatter suitable for log aggregation pipelines."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        extras = {k: v for k, v in record.__dict__.items() if k not in _STANDARD_RECORD_ATTRS}
        if extras:
            payload["extra"] = extras
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str, ensure_ascii=False)


def configure_logging(settings: Settings) -> None:
    """Attach console (and optional rotating file) handlers to the ``docuai`` logger once."""
    global _configured
    with _lock:
        if _configured:
            return

        cfg = settings.logging
        level = logging.getLevelName(cfg.level)
        formatter: logging.Formatter = (
            JsonFormatter() if cfg.json_format else logging.Formatter(cfg.format)
        )

        logger = logging.getLogger(ROOT_LOGGER_NAME)
        logger.setLevel(level)
        logger.propagate = False
        for existing in list(logger.handlers):
            logger.removeHandler(existing)

        console = logging.StreamHandler(sys.stderr)
        console.setFormatter(formatter)
        logger.addHandler(console)

        if cfg.file_path:
            log_path = settings.resolve_path(cfg.file_path)
            try:
                log_path.parent.mkdir(parents=True, exist_ok=True)
                file_handler = RotatingFileHandler(
                    log_path,
                    maxBytes=cfg.max_bytes,
                    backupCount=cfg.backup_count,
                    encoding="utf-8",
                    delay=True,
                )
            except OSError as exc:
                logger.warning("File logging disabled; cannot write to %s: %s", log_path, exc)
            else:
                file_handler.setFormatter(formatter)
                logger.addHandler(file_handler)

        _configured = True


def get_logger(name: str) -> logging.Logger:
    """Return a logger within the ``docuai`` namespace (no configuration side effects)."""
    if name != ROOT_LOGGER_NAME and not name.startswith(f"{ROOT_LOGGER_NAME}."):
        name = f"{ROOT_LOGGER_NAME}.{name}"
    return logging.getLogger(name)
