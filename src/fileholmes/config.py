"""Centralized configuration for FileHolmes using Pydantic Settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_EXCLUDED_DIRS: tuple[str, ...] = (
    # Windows OS & system folders
    "Windows",
    "Program Files",
    "Program Files (x86)",
    "ProgramData",
    "$Recycle.Bin",
    "System Volume Information",
    "Recovery",
    "PerfLogs",
    "$WinREAgent",
    "MSOCache",
    "Config.Msi",
    # OS & browser temporary/cache directories
    "AppData",
    "Temp",
    "Cache",
    "Code Cache",
    "GPUCache",
    # Heavy VCS / build / virtual-env / toolchain caches
    ".git",
    ".venv",
    "venv",
    "anaconda3",
    "miniconda3",
    ".conda",
    ".gradle",
    ".m2",
    ".npm",
    ".cargo",
    ".rustup",
    ".nuget",
    ".vscode",
    "site-packages",
    "__pycache__",
    "node_modules",
    ".pytest_cache",
    ".ruff_cache",
)

DEFAULT_EXCLUDED_PATTERNS: tuple[str, ...] = (
    "*.tmp",
    "*.temp",
    "~$*",
    "Thumbs.db",
    "desktop.ini",
)


class Settings(BaseSettings):
    """Application settings loaded from defaults, `.env`, and `FILEHOLMES_*` env vars."""

    model_config = SettingsConfigDict(
        env_prefix="FILEHOLMES_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "FileHolmes"
    data_dir: Path = Path("data")
    db_path: Path | None = None
    log_dir: Path | None = None

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    redact_sensitive_logs: bool = True

    default_excluded_dirs: tuple[str, ...] = DEFAULT_EXCLUDED_DIRS
    user_excluded_dirs: tuple[str, ...] = ()
    excluded_patterns: tuple[str, ...] = DEFAULT_EXCLUDED_PATTERNS
    user_excluded_patterns: tuple[str, ...] = ()

    follow_symlinks: bool = False
    scan_batch_size: int = Field(default=500, ge=1, le=10_000)
    hash_chunk_size_bytes: int = Field(default=1024 * 1024, ge=4096)

    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2:3b"
    ollama_timeout_seconds: float = Field(default=120.0, gt=0.0, le=300.0)

    @field_validator("data_dir", "db_path", "log_dir", mode="after")
    @classmethod
    def _normalize_path(cls, value: Path | None) -> Path | None:
        """Expand user home (`~`) and normalize relative paths to absolute paths."""
        if value is None:
            return None
        return value.expanduser().resolve()

    @property
    def resolved_db_path(self) -> Path:
        """Return explicit `db_path` if set, otherwise `<data_dir>/fileholmes.db`."""
        return self.db_path if self.db_path is not None else self.data_dir / "fileholmes.db"

    @property
    def resolved_log_dir(self) -> Path:
        """Return explicit `log_dir` if set, otherwise `<data_dir>/logs`."""
        return self.log_dir if self.log_dir is not None else self.data_dir / "logs"

    def all_excluded_dir_names(self) -> frozenset[str]:
        """Return case-normalized directory names skipped during traversal."""
        combined = (*self.default_excluded_dirs, *self.user_excluded_dirs)
        return frozenset(name.strip().lower() for name in combined if name.strip())

    def all_excluded_patterns(self) -> tuple[str, ...]:
        """Return combined built-in and user-defined glob exclusion patterns."""
        combined = (*self.excluded_patterns, *self.user_excluded_patterns)
        return tuple(p.strip() for p in combined if p.strip())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance (call `get_settings.cache_clear()` in tests)."""
    return Settings()
