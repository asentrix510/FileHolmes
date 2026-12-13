"""Structured logging with sensitive-content redaction for FileHolmes."""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from typing import Any

from fileholmes.config import Settings

SENSITIVE_EXTRA_KEYS: frozenset[str] = frozenset(
    {
        "extracted_text",
        "document_text",
        "chunk_content",
        "raw_content",
        "api_key",
        "password",
        "secret",
        "token",
    }
)

_SECRET_KV_RE = re.compile(
    r"(?i)\b(api_key|password|secret|token)\s*([:=])\s*([^\s,;]+)"
)
_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9\-._~+/]+=*")


def redact_text(value: str) -> str:
    """Mask credential-like patterns inside log message strings."""
    masked = _BEARER_RE.sub("Bearer [REDACTED]", value)
    return _SECRET_KV_RE.sub(r"\1\2[REDACTED]", masked)


class SensitiveDataFilter(logging.Filter):
    """Redacts secrets and raw document text before log records hit handlers."""

    def __init__(self, enabled: bool = True) -> None:
        super().__init__()
        self.enabled = enabled

    def filter(self, record: logging.LogRecord) -> bool:
        """Mutate record in-place once across handlers to redact sensitive fields."""
        if not self.enabled or getattr(record, "_fileholmes_redacted", False):
            return True

        # Format message first so `%s` args are also inspected and safely sanitized.
        rendered = record.getMessage()
        sanitized = redact_text(rendered)
        if sanitized != rendered:
            record.msg = sanitized
            record.args = ()

        for key in SENSITIVE_EXTRA_KEYS:
            if key in record.__dict__:
                val = record.__dict__[key]
                if isinstance(val, str):
                    record.__dict__[key] = f"[REDACTED ({len(val)} chars)]"
                else:
                    record.__dict__[key] = "[REDACTED]"

        record._fileholmes_redacted = True
        return True


class JsonLineFormatter(logging.Formatter):
    """Formats log records as single-line JSON objects for structured file logs."""

    _RESERVED_ATTRS: frozenset[str] = frozenset(
        logging.LogRecord("", 0, "", 0, "", (), None).__dict__
    )

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        for key, value in record.__dict__.items():
            if key not in self._RESERVED_ATTRS and not key.startswith("_"):
                is_json_scalar = isinstance(value, (str, int, float, bool, type(None)))
                payload[key] = value if is_json_scalar else str(value)

        return json.dumps(payload, ensure_ascii=False)


def configure_logging(settings: Settings, *, enable_file_logging: bool = True) -> logging.Logger:
    """Configure the root `fileholmes` logger idempotently and return it."""
    logger = logging.getLogger("fileholmes")
    logger.setLevel(getattr(logging, settings.log_level))
    logger.propagate = False

    # Close existing handlers before replacing them so Windows releases file locks.
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    redaction_filter = SensitiveDataFilter(enabled=settings.redact_sensitive_logs)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(getattr(logging, settings.log_level))
    console_handler.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
    )
    console_handler.addFilter(redaction_filter)
    logger.addHandler(console_handler)

    if enable_file_logging:
        log_dir = settings.resolved_log_dir
        log_dir.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            log_dir / "fileholmes.log",
            maxBytes=5_000_000,
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setLevel(getattr(logging, settings.log_level))
        file_handler.setFormatter(JsonLineFormatter())
        file_handler.addFilter(redaction_filter)
        logger.addHandler(file_handler)

    return logger
