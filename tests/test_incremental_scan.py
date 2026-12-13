"""Integration tests for incremental rescanning (added, modified, unchanged, deleted)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from fileholmes.config import Settings
from fileholmes.db import FileRepository, connect_db, initialize_schema
from fileholmes.scanner import scan_and_index


def test_incremental_scan_skips_unchanged_and_tracks_add_modify_delete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root_a = tmp_path / "root_a"
    root_b = tmp_path / "root_b"
    locked = root_a / "locked"
    root_a.mkdir()
    root_b.mkdir()
    locked.mkdir()

    stay_file = root_a / "stay.txt"
    edit_file = root_a / "edit.txt"
    remove_file = root_a / "remove.txt"
    locked_child = locked / "secret.txt"
    other_root_file = root_b / "untouched.txt"

    stay_file.write_text("same", encoding="utf-8")
    edit_file.write_text("v1", encoding="utf-8")
    remove_file.write_text("bye", encoding="utf-8")
    locked_child.write_text("protected", encoding="utf-8")
    other_root_file.write_text("separate root", encoding="utf-8")

    settings = Settings(data_dir=tmp_path / "app")
    conn = connect_db(settings.resolved_db_path)

    try:
        initialize_schema(conn)
        repo = FileRepository(conn)

        # 1. Initial scan of both roots.
        first = scan_and_index([root_a, root_b], settings, repo)
        assert first.files_added == 5
        assert first.files_indexed == 5
        assert repo.count_files() == 5

        # 2. Immediate rescan of root_a: nothing changed -> 0 upserts!
        upsert_calls = 0
        orig_upsert_files = repo.upsert_files

        def counting_upsert(files, indexed_at=None):
            nonlocal upsert_calls
            upsert_calls += 1
            return orig_upsert_files(files, indexed_at=indexed_at)

        monkeypatch.setattr(repo, "upsert_files", counting_upsert)

        second = scan_and_index([root_a], settings, repo)
        assert second.files_unchanged == 4
        assert second.files_indexed == 0
        assert second.files_deleted == 0
        assert upsert_calls == 0

        # 3. Add a file, modify a file, delete a file, and lock `locked/` during rescan.
        new_file = root_a / "new.txt"
        new_file.write_text("fresh", encoding="utf-8")
        edit_file.write_text("v2-longer-content", encoding="utf-8")
        remove_file.unlink()

        real_scandir = os.scandir

        def lock_subdir(path: Path | str):
            if Path(path) == locked:
                raise PermissionError("Locked during rescan")
            return real_scandir(path)

        monkeypatch.setattr("fileholmes.scanner.walker.os.scandir", lock_subdir)

        third = scan_and_index([root_a], settings, repo)
        assert third.files_added == 1
        assert third.files_modified == 1
        assert third.files_unchanged == 1  # stay.txt
        assert third.files_deleted == 1  # remove.txt
        assert third.errors_count == 1  # locked/

        # remove.txt is marked deleted, locked_child is NOT falsely marked deleted,
        # and root_b's untouched.txt remains active!
        removed_row = repo.get_file_by_path(str(remove_file.resolve()))
        assert removed_row is not None
        assert removed_row["scan_status"] == "deleted"

        locked_row = repo.get_file_by_path(str(locked_child.resolve()))
        assert locked_row is not None
        assert locked_row["scan_status"] == "indexed"

        other_row = repo.get_file_by_path(str(other_root_file.resolve()))
        assert other_row is not None
        assert other_row["scan_status"] == "indexed"

        # Active indexed files: stay, edit, new, locked_child, other_root_file = 5
        assert repo.count_files(status="indexed") == 5
        assert repo.count_files(status="deleted") == 1
    finally:
        conn.close()
