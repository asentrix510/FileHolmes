"""Unit tests for stat-based metadata and MIME extraction."""

from __future__ import annotations

import os
from datetime import UTC
from pathlib import Path
from types import SimpleNamespace

from fileholmes.scanner.metadata import extract_metadata, guess_mime_type
from fileholmes.scanner.walker import DiscoveredFile


def test_extract_metadata_from_real_file(tmp_path: Path) -> None:
    sample = tmp_path / "Notes.PDF"
    sample.write_bytes(b"1234567890")

    discovered = DiscoveredFile(
        path=sample,
        name=sample.name,
        parent_path=tmp_path,
        stat_result=os.stat(sample),
    )
    meta = extract_metadata(discovered)

    assert meta.name == "Notes.PDF"
    assert meta.extension == ".pdf"
    assert meta.size_bytes == 10
    assert meta.mime_type == "application/pdf"
    assert meta.modified_at.tzinfo == UTC
    assert meta.created_at is not None
    assert meta.created_at.tzinfo == UTC


def test_extract_metadata_handles_no_extension_and_missing_birthtime(tmp_path: Path) -> None:
    sample = tmp_path / "README"
    sample.write_text("hello", encoding="utf-8")

    fake_stat = SimpleNamespace(st_size=5, st_mtime=1_700_000_000.0)
    discovered = DiscoveredFile(
        path=sample,
        name=sample.name,
        parent_path=tmp_path,
        stat_result=fake_stat,  # type: ignore[arg-type]
    )
    meta = extract_metadata(discovered)

    assert meta.extension == ""
    assert meta.mime_type is None
    assert meta.created_at is None
    assert meta.modified_at.year == 2023


def test_guess_mime_type_handles_common_dev_and_unknown_extensions() -> None:
    assert guess_mime_type("notes.md") == "text/markdown"
    assert guess_mime_type("app.py") == "text/x-python"
    assert guess_mime_type("archive.unknownext999") is None
