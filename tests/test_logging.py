"""Unit tests for structured logging and sensitive-data redaction."""

import json
import logging
from pathlib import Path

import pytest

from fileholmes.config import Settings
from fileholmes.logging_config import configure_logging


def _close_fileholmes_handlers() -> None:
    logger = logging.getLogger("fileholmes")
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()


def test_sensitive_fields_and_tokens_are_redacted_in_json_log(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, log_level="INFO", redact_sensitive_logs=True)
    logger = configure_logging(settings, enable_file_logging=True)

    try:
        logger.info(
            "Connected using Bearer abc123xyz and api_key=my_secret_key",
            extra={"extracted_text": "Confidential salary report", "file_count": 42},
        )
    finally:
        _close_fileholmes_handlers()

    log_file = settings.resolved_log_dir / "fileholmes.log"
    assert log_file.exists()

    lines = log_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    payload = json.loads(lines[0])

    assert payload["level"] == "INFO"
    assert "abc123xyz" not in payload["message"]
    assert "my_secret_key" not in payload["message"]
    assert "Bearer [REDACTED]" in payload["message"]
    assert "api_key=[REDACTED]" in payload["message"]
    assert payload["extracted_text"] == "[REDACTED (26 chars)]"
    assert payload["file_count"] == 42


def test_reconfiguring_logging_does_not_duplicate_handlers(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    settings = Settings(data_dir=tmp_path, log_level="DEBUG")
    configure_logging(settings, enable_file_logging=False)
    logger = configure_logging(settings, enable_file_logging=False)

    try:
        assert len(logger.handlers) == 1
        assert caplog is not None
    finally:
        _close_fileholmes_handlers()


def test_child_logger_propagates_and_still_redacts(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, log_level="INFO", redact_sensitive_logs=True)
    configure_logging(settings, enable_file_logging=True)
    child_logger = logging.getLogger("fileholmes.scanner")

    try:
        child_logger.info("Scanning with secret=topsecret", extra={"document_text": "hello"})
    finally:
        _close_fileholmes_handlers()

    lines = (settings.resolved_log_dir / "fileholmes.log").read_text(encoding="utf-8").splitlines()
    payload = json.loads(lines[0])
    assert payload["logger"] == "fileholmes.scanner"
    assert "topsecret" not in payload["message"]
    assert payload["document_text"] == "[REDACTED (5 chars)]"
