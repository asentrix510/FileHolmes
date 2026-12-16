"""Unit tests for streaming SHA-256 hashing and size-grouped duplicate detection."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from fileholmes.config import Settings
from fileholmes.db import FileRepository, connect_db, initialize_schema
from fileholmes.intel import compute_sha256, find_duplicates
from fileholmes.scanner import scan_and_index


def test_compute_sha256_streams_across_chunks_and_handles_empty_file(tmp_path: Path) -> None:
    empty = tmp_path / "empty.bin"
    empty.write_bytes(b"")
    assert compute_sha256(empty) == hashlib.sha256(b"").hexdigest()

    payload = b"FileHolmes-streaming-hash-test-payload"
    sample = tmp_path / "sample.bin"
    sample.write_bytes(payload)
    # Tiny chunk_size=5 forces multiple read iterations.
    assert compute_sha256(sample, chunk_size=5) == hashlib.sha256(payload).hexdigest()

    with pytest.raises(ValueError):
        compute_sha256(sample, chunk_size=0)


def test_find_duplicates_handles_name_and_size_collisions_and_caches_hashes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace = tmp_path / "files"
    (workspace / "a").mkdir(parents=True)
    (workspace / "b").mkdir(parents=True)

    # Same name, different content & size -> NOT duplicates
    (workspace / "a" / "report.txt").write_bytes(b"short")
    (workspace / "b" / "report.txt").write_bytes(b"much longer report")

    # Same size (4 bytes), different content -> NOT duplicates
    (workspace / "a" / "same_size_1.bin").write_bytes(b"ABCD")
    (workspace / "b" / "same_size_2.bin").write_bytes(b"WXYZ")

    # Different names, identical content (3 copies of 12 bytes -> 24 bytes wasted)
    dup_bytes = b"exact-copy-1"
    (workspace / "a" / "orig.pdf").write_bytes(dup_bytes)
    (workspace / "b" / "backup.pdf").write_bytes(dup_bytes)
    (workspace / "b" / "final_final.pdf").write_bytes(dup_bytes)

    # Unique size file -> should never be hashed
    unique_path = workspace / "a" / "unique_size.txt"
    unique_path.write_bytes(b"unique-17-bytes!!")

    settings = Settings(data_dir=tmp_path / "app")
    conn = connect_db(settings.resolved_db_path)
    try:
        initialize_schema(conn)
        repo = FileRepository(conn)
        scan_and_index([workspace], settings, repo)

        groups = find_duplicates(conn)
        assert len(groups) == 1
        assert groups[0].size_bytes == len(dup_bytes)
        assert groups[0].wasted_bytes == len(dup_bytes) * 2
        assert {f.name for f in groups[0].files} == {
            "orig.pdf",
            "backup.pdf",
            "final_final.pdf",
        }

        # Unique-size file should still have sha256=NULL (zero wasted disk read).
        unique_row = repo.get_file_by_path(str(unique_path.resolve()))
        assert unique_row is not None
        assert unique_row["sha256"] is None

        # Second call should reuse cached SHA-256 without invoking compute_sha256 again.
        def fail_if_called(*args, **kwargs):
            raise AssertionError("compute_sha256 should not run when hashes are cached")

        monkeypatch.setattr("fileholmes.intel.duplicates.compute_sha256", fail_if_called)
        cached_groups = find_duplicates(conn)
        assert len(cached_groups) == 1
        assert cached_groups[0].sha256 == groups[0].sha256

        # If a user deletes copies manually on disk later, cached duplicates must prune them.
        (workspace / "b" / "backup.pdf").unlink()
        (workspace / "b" / "final_final.pdf").unlink()
        assert find_duplicates(conn) == []
        deleted_row = repo.get_file_by_path(str((workspace / "b" / "backup.pdf").resolve()))
        assert deleted_row is not None
        assert deleted_row["scan_status"] == "deleted"
    finally:
        conn.close()


def test_find_duplicates_ignores_empty_files_by_default(tmp_path: Path) -> None:
    workspace = tmp_path / "ws_empty"
    workspace.mkdir()
    (workspace / "empty1.txt").write_bytes(b"")
    (workspace / "empty2.txt").write_bytes(b"")

    settings = Settings(data_dir=tmp_path / "app_empty")
    conn = connect_db(settings.resolved_db_path)
    try:
        initialize_schema(conn)
        scan_and_index([workspace], settings, FileRepository(conn))

        assert find_duplicates(conn) == []
        empty_groups = find_duplicates(conn, include_empty=True)
        assert len(empty_groups) == 1
        assert empty_groups[0].wasted_bytes == 0
    finally:
        conn.close()


def test_find_duplicates_skips_missing_candidate_gracefully(tmp_path: Path) -> None:
    workspace = tmp_path / "ws_missing"
    workspace.mkdir()
    vanished = workspace / "vanished.bin"
    kept = workspace / "kept.bin"
    vanished.write_bytes(b"123456")
    kept.write_bytes(b"123456")

    settings = Settings(data_dir=tmp_path / "app_missing")
    conn = connect_db(settings.resolved_db_path)
    try:
        initialize_schema(conn)
        scan_and_index([workspace], settings, FileRepository(conn))

        # Delete `vanished.bin` after scan; only `kept.bin` remains readable -> no group.
        vanished.unlink()
        assert find_duplicates(conn) == []
    finally:
        conn.close()
