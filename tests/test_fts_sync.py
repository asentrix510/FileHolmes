"""Tests for SQLite FTS5 virtual tables and incremental index sync."""

from __future__ import annotations

import os
from pathlib import Path

from fileholmes.config import Settings
from fileholmes.db import FileRepository, connect_db, initialize_schema
from fileholmes.extract import ingest_documents
from fileholmes.scanner import scan_and_index
from fileholmes.search import sync_fts_index


def test_fts_sync_indexes_files_and_chunks_incrementally(tmp_path: Path) -> None:
    workspace = tmp_path / "notes"
    workspace.mkdir()
    doc = workspace / "résumé_notes.txt"
    doc.write_text("Operating systems manage CPU scheduling and paging.", encoding="utf-8")
    pic = workspace / "vacation_photo.png"
    pic.write_bytes(b"\x89PNG")

    settings = Settings(data_dir=tmp_path / "app")
    conn = connect_db(settings.resolved_db_path)

    try:
        initialize_schema(conn)
        repo = FileRepository(conn)
        scan_and_index([workspace], settings, repo)
        ingest_documents(conn)

        first = sync_fts_index(conn)
        assert first.files_indexed == 2
        assert first.chunks_indexed == 1

        # Diacritic-insensitive Unicode matching works for filenames & chunk content.
        file_hits = conn.execute(
            "SELECT rowid, name FROM files_fts WHERE files_fts MATCH 'resume'"
        ).fetchall()
        assert len(file_hits) == 1
        assert file_hits[0]["name"] == "résumé_notes.txt"

        chunk_hits = conn.execute(
            "SELECT rowid, file_id FROM chunks_fts WHERE chunks_fts MATCH 'scheduling'"
        ).fetchall()
        assert len(chunk_hits) == 1

        # Re-syncing with no changes is a zero-work no-op.
        second = sync_fts_index(conn)
        assert (second.files_removed, second.files_indexed) == (0, 0)
        assert (second.chunks_removed, second.chunks_indexed) == (0, 0)

        # Edit `doc` and delete `pic`, then re-scan/re-ingest/re-sync.
        doc.write_text("Deadlock prevention and banker algorithm notes.", encoding="utf-8")
        new_ts = doc.stat().st_mtime + 10
        os.utime(doc, (new_ts, new_ts))
        pic.unlink()

        scan_and_index([workspace], settings, repo)
        ingest_documents(conn)
        third = sync_fts_index(conn)

        assert third.files_removed == 2  # `pic` deleted + `doc` indexed_at updated
        assert third.files_indexed == 1  # updated `doc` re-indexed
        assert third.chunks_removed == 1
        assert third.chunks_indexed == 1

        old_hits = conn.execute(
            "SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH 'scheduling'"
        ).fetchall()
        assert old_hits == []

        new_hits = conn.execute(
            "SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH 'banker'"
        ).fetchall()
        assert len(new_hits) == 1
    finally:
        conn.close()
