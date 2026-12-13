"""Unit tests for SQLite WAL connection, schema, and batched repository upserts."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from fileholmes.db import FileRepository, connect_db, initialize_schema
from fileholmes.scanner.metadata import FileMetadata
from fileholmes.scanner.walker import DiscoveredFolder


def test_connect_db_enables_wal_and_foreign_keys(tmp_path: Path) -> None:
    db_path = tmp_path / "nested" / "test.db"
    conn = connect_db(db_path)
    try:
        initialize_schema(conn)
        # Re-running schema init must be safe (idempotent).
        initialize_schema(conn)

        journal = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        fk = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        assert str(journal).lower() == "wal"
        assert int(fk) == 1
    finally:
        conn.close()


def test_upsert_folders_and_files_links_relations_and_clears_stale_hash(tmp_path: Path) -> None:
    conn = connect_db(tmp_path / "index.db")
    try:
        initialize_schema(conn)
        repo = FileRepository(conn)

        root = tmp_path / "root"
        sub = root / "sub"
        repo.upsert_folders(
            [
                DiscoveredFolder(path=root, name="root", parent_path=None),
                DiscoveredFolder(path=sub, name="sub", parent_path=root),
            ]
        )
        assert repo.count_folders() == 2

        file_path = sub / "notes.txt"
        t1 = datetime(2026, 1, 1, tzinfo=UTC)
        repo.upsert_files(
            [
                FileMetadata(
                    path=file_path,
                    parent_path=sub,
                    name="notes.txt",
                    extension=".txt",
                    size_bytes=100,
                    mime_type="text/plain",
                    created_at=t1,
                    modified_at=t1,
                )
            ]
        )
        assert repo.count_files() == 1

        # Simulate a cached SHA-256 hash stored on the row.
        with conn:
            conn.execute("UPDATE files SET sha256 = 'abc123' WHERE path = ?", (str(file_path),))

        # Re-upserting with identical size/modified_at preserves sha256.
        repo.upsert_files(
            [
                FileMetadata(
                    path=file_path,
                    parent_path=sub,
                    name="notes.txt",
                    extension=".txt",
                    size_bytes=100,
                    mime_type="text/plain",
                    created_at=t1,
                    modified_at=t1,
                )
            ]
        )
        row = repo.get_file_by_path(str(file_path))
        assert row is not None
        assert row["folder_id"] is not None
        assert row["sha256"] == "abc123"

        # Modifying size invalidates the stale sha256 automatically.
        repo.upsert_files(
            [
                FileMetadata(
                    path=file_path,
                    parent_path=sub,
                    name="notes.txt",
                    extension=".txt",
                    size_bytes=200,
                    mime_type="text/plain",
                    created_at=t1,
                    modified_at=t1,
                )
            ]
        )
        updated = repo.get_file_by_path(str(file_path))
        assert updated is not None
        assert updated["size"] == 200
        assert updated["sha256"] is None
    finally:
        conn.close()
