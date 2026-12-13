"""Integration tests for the Milestone 1 scanner-to-SQLite pipeline."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from fileholmes.config import Settings
from fileholmes.db import FileRepository, connect_db, initialize_schema
from fileholmes.scanner import ScanProgress, scan_and_index


def test_scan_and_index_persists_folders_files_and_reports_progress(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace = tmp_path / "workspace"
    docs = workspace / "docs"
    locked = workspace / "locked"
    ignored = workspace / "node_modules"
    docs.mkdir(parents=True)
    locked.mkdir()
    ignored.mkdir()

    (docs / "a.txt").write_text("alpha", encoding="utf-8")
    (docs / "b.md").write_text("# beta", encoding="utf-8")
    (docs / "c.tmp").write_text("temp", encoding="utf-8")
    (workspace / "README").write_text("root readme", encoding="utf-8")
    (ignored / "pkg.js").write_text("ignored", encoding="utf-8")

    real_scandir = os.scandir

    def fake_scandir(path: Path | str):
        if Path(path) == locked:
            raise PermissionError("Locked")
        return real_scandir(path)

    monkeypatch.setattr("fileholmes.scanner.walker.os.scandir", fake_scandir)

    settings = Settings(data_dir=tmp_path / "app_data", scan_batch_size=2)
    conn = connect_db(settings.resolved_db_path)
    progress_updates: list[ScanProgress] = []

    try:
        initialize_schema(conn)
        repo = FileRepository(conn)

        summary = scan_and_index(
            [workspace],
            settings,
            repo,
            progress_callback=progress_updates.append,
        )

        # Folders: workspace + docs (locked errored, node_modules excluded)
        assert summary.folders_scanned == 2
        # Files: README, a.txt, b.md (c.tmp excluded)
        assert summary.files_indexed == 3
        assert summary.errors_count == 1
        assert summary.duration_seconds >= 0.0

        assert repo.count_folders() == 2
        assert repo.count_files() == 3
        assert len(progress_updates) >= 2

        row = repo.get_file_by_path(str((docs / "b.md").resolve()))
        assert row is not None
        assert row["extension"] == ".md"
        assert row["mime_type"] == "text/markdown"
        assert row["folder_id"] is not None
    finally:
        conn.close()
