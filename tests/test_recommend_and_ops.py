"""Tests for recommendations engine and safe file operations (path guard, dry-run, undo)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from fileholmes.config import Settings
from fileholmes.db import FileRepository, connect_db, initialize_schema
from fileholmes.ops import (
    UnsafePathError,
    execute_operation,
    list_operation_history,
    preview_operation,
    undo_operation,
    validate_safe_path,
)
from fileholmes.recommend import generate_recommendations, update_recommendation_status
from fileholmes.scanner import scan_and_index


def test_generate_recommendations_and_status_lifecycle(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    clutter = workspace / "Downloads"
    clutter.mkdir(parents=True)

    # Create duplicate files
    (clutter / "dup1.txt").write_bytes(b"identical-data")
    (workspace / "dup2.txt").write_bytes(b"identical-data")

    # Create clutter across 3+ categories + one stale large file
    (clutter / "pic.png").write_bytes(b"img")
    (clutter / "clip.mp4").write_bytes(b"vid")
    (clutter / "app.py").write_text("print(1)", encoding="utf-8")
    old_iso = clutter / "old_backup.zip"
    old_iso.write_bytes(b"z" * 2048)
    os.utime(old_iso, (1_500_000_000, 1_500_000_000))

    settings = Settings(data_dir=tmp_path / "app")
    conn = connect_db(settings.resolved_db_path)

    try:
        initialize_schema(conn)
        scan_and_index([workspace], settings, FileRepository(conn))

        recs = generate_recommendations(
            conn,
            clutter_file_threshold=4,
            stale_days=180,
            large_file_bytes=1024,
        )
        rec_types = {r.recommendation_type for r in recs}
        assert rec_types == {"duplicate_cleanup", "cluttered_folder", "stale_large_file"}

        # Idempotent re-generation doesn't duplicate pending recommendations.
        recs_again = generate_recommendations(
            conn,
            clutter_file_threshold=4,
            stale_days=180,
            large_file_bytes=1024,
        )
        assert len(recs_again) == len(recs)

        updated = update_recommendation_status(conn, recs[0].id, "accepted")
        assert updated is not None
        assert updated.status == "accepted"
    finally:
        conn.close()


def test_safe_ops_blocks_path_traversal_previews_executes_and_undoes(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    outside = tmp_path / "outside_secret"
    workspace.mkdir()
    outside.mkdir()

    src_file = workspace / "draft.txt"
    src_file.write_text("important notes", encoding="utf-8")
    outside_file = outside / "password.txt"
    outside_file.write_text("secret", encoding="utf-8")

    allowed = [workspace]

    # 1. Path traversal & protected paths blocked
    with pytest.raises(UnsafePathError):
        validate_safe_path(workspace / ".." / "outside_secret" / "password.txt", allowed)
    with pytest.raises(UnsafePathError):
        validate_safe_path(workspace, allowed, allow_root_itself=False)
    with pytest.raises(UnsafePathError):
        validate_safe_path(Path("C:\\Windows\\System32\\drivers"), allowed)

    settings = Settings(data_dir=tmp_path / "app")
    conn = connect_db(settings.resolved_db_path)
    try:
        initialize_schema(conn)
        scan_and_index([workspace], settings, FileRepository(conn))

        # 2. Dry-run preview does not create directory yet
        new_dir = workspace / "Organized"
        dir_prev = preview_operation("mkdir", new_dir, None, allowed)
        assert dir_prev.valid is True
        assert not new_dir.exists()

        mkdir_rec = execute_operation(conn, "mkdir", new_dir, None, allowed)
        assert new_dir.is_dir()

        # 3. Preview & execute move into Organized/
        dest_file = new_dir / "draft.txt"
        move_prev = preview_operation("move", src_file, dest_file, allowed)
        assert move_prev.valid is True

        move_rec = execute_operation(conn, "move", src_file, dest_file, allowed)
        assert not src_file.exists()
        assert dest_file.exists()

        # SQLite path updated in sync
        moved_row = conn.execute("SELECT path, name FROM files").fetchone()
        assert moved_row["path"] == str(dest_file.resolve())

        # 4. Preview blocks collision / rename across folders
        bad_rename = preview_operation("rename", dest_file, workspace / "x.txt", allowed)
        assert bad_rename.valid is False

        # 5. Undo move -> file returns, then undo mkdir -> directory removed
        undone_move = undo_operation(conn, move_rec.id, allowed)
        assert undone_move.status == "undone"
        assert src_file.exists()
        assert not dest_file.exists()

        undone_mkdir = undo_operation(conn, mkdir_rec.id, allowed)
        assert undone_mkdir.status == "undone"
        assert not new_dir.exists()

        # Double undo is rejected
        with pytest.raises(ValueError):
            undo_operation(conn, move_rec.id, allowed)

        assert len(list_operation_history(conn)) == 2
    finally:
        conn.close()
