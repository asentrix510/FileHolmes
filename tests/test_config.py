"""Unit tests for FileHolmes centralized configuration."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from fileholmes.config import Settings, get_settings


def test_default_resolved_paths_use_data_dir(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)

    assert settings.resolved_db_path == tmp_path.resolve() / "fileholmes.db"
    assert settings.resolved_log_dir == tmp_path.resolve() / "logs"


def test_explicit_db_and_log_paths_override_data_dir(tmp_path: Path) -> None:
    custom_db = tmp_path / "custom" / "index.sqlite"
    custom_logs = tmp_path / "custom_logs"
    settings = Settings(data_dir=tmp_path, db_path=custom_db, log_dir=custom_logs)

    assert settings.resolved_db_path == custom_db.resolve()
    assert settings.resolved_log_dir == custom_logs.resolve()


def test_excluded_dir_names_are_case_normalized() -> None:
    settings = Settings(user_excluded_dirs=("  MySecretFolder  ", "Build"))
    excluded = settings.all_excluded_dir_names()

    assert "windows" in excluded
    assert "node_modules" in excluded
    assert "mysecretfolder" in excluded
    assert "build" in excluded


def test_env_var_overrides_and_cache_clear(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("FILEHOLMES_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("FILEHOLMES_SCAN_BATCH_SIZE", "250")
    monkeypatch.setenv("FILEHOLMES_FOLLOW_SYMLINKS", "false")
    get_settings.cache_clear()

    try:
        settings = get_settings()
        assert settings.data_dir == tmp_path.resolve()
        assert settings.scan_batch_size == 250
        assert settings.follow_symlinks is False
    finally:
        get_settings.cache_clear()


def test_invalid_scan_batch_size_raises_validation_error() -> None:
    with pytest.raises(ValidationError):
        Settings(scan_batch_size=0)
