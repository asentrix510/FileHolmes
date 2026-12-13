"""Stat-based file metadata and extension-based MIME extraction."""

from __future__ import annotations

import mimetypes
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from fileholmes.intel.classifier import FileCategory, classify_extension
from fileholmes.scanner.walker import DiscoveredFile

# Ensure common developer document/code types resolve consistently across Windows setups.
_EXTRA_MIME_TYPES: dict[str, str] = {
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".toml": "application/toml",
    ".yaml": "application/yaml",
    ".yml": "application/yaml",
    ".ts": "text/typescript",
    ".tsx": "text/typescript",
    ".jsx": "text/javascript",
    ".py": "text/x-python",
    ".log": "text/plain",
}

for _ext, _mime in _EXTRA_MIME_TYPES.items():
    mimetypes.add_type(_mime, _ext, strict=False)


@dataclass(frozen=True, slots=True)
class FileMetadata:
    """Structured metadata collected for a file without reading its contents."""

    path: Path
    parent_path: Path
    name: str
    extension: str
    size_bytes: int
    mime_type: str | None
    created_at: datetime | None
    modified_at: datetime
    category: FileCategory = "other"


def _to_utc_datetime(timestamp: float | None) -> datetime | None:
    """Convert a POSIX timestamp to a timezone-aware UTC datetime when valid."""
    if timestamp is None or timestamp < 0:
        return None
    return datetime.fromtimestamp(timestamp, tz=UTC)


def guess_mime_type(file_name: str) -> str | None:
    """Guess MIME type from filename/extension only (returns None if unknown)."""
    mime, _ = mimetypes.guess_type(file_name, strict=False)
    return mime


def extract_metadata(discovered: DiscoveredFile) -> FileMetadata:
    """Build `FileMetadata` from a `DiscoveredFile` using cached `os.stat_result`."""
    st: os.stat_result = discovered.stat_result
    extension = discovered.path.suffix.lower()

    # Python 3.12+ provides `st_birthtime` on Windows/macOS for true creation time.
    raw_birth = getattr(st, "st_birthtime", None)
    created_at = _to_utc_datetime(raw_birth)
    modified_at = datetime.fromtimestamp(st.st_mtime, tz=UTC)

    return FileMetadata(
        path=discovered.path,
        parent_path=discovered.parent_path,
        name=discovered.name,
        extension=extension,
        size_bytes=st.st_size,
        mime_type=guess_mime_type(discovered.name),
        created_at=created_at,
        modified_at=modified_at,
        category=classify_extension(extension),
    )
