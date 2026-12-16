"""SQLite FTS5 full-text index synchronization."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class FtsSyncSummary:
    """Counts summarizing one incremental FTS5 sync pass."""

    files_removed: int
    files_indexed: int
    chunks_removed: int
    chunks_indexed: int


def sync_fts_index(conn: sqlite3.Connection) -> FtsSyncSummary:
    """Incrementally synchronize `files_fts` and `chunks_fts` with base tables."""
    with conn:
        # 1. Remove deleted or updated files from files_fts so updated rows re-index cleanly.
        cur_f_del = conn.execute(
            """
            DELETE FROM files_fts
            WHERE rowid NOT IN (SELECT id FROM files WHERE scan_status = 'indexed')
               OR EXISTS (
                   SELECT 1 FROM files f
                   WHERE f.id = files_fts.rowid
                     AND f.indexed_at != files_fts.indexed_at
               )
            """
        )
        files_removed = cur_f_del.rowcount

        # 2. Insert active indexed files missing from files_fts.
        cur_f_ins = conn.execute(
            """
            INSERT INTO files_fts (rowid, name, extension, path, category, indexed_at)
            SELECT id, name, extension, path, COALESCE(category, 'other'), indexed_at
            FROM files
            WHERE scan_status = 'indexed'
              AND id NOT IN (SELECT rowid FROM files_fts)
            """
        )
        files_indexed = cur_f_ins.rowcount

        # 3. Remove chunks whose chunk row disappeared or whose parent file is no longer indexed.
        cur_c_del = conn.execute(
            """
            DELETE FROM chunks_fts
            WHERE rowid NOT IN (
                SELECT dc.id
                FROM document_chunks dc
                JOIN documents d ON d.id = dc.document_id
                JOIN files f ON f.id = d.file_id
                WHERE f.scan_status = 'indexed'
            )
            """
        )
        chunks_removed = cur_c_del.rowcount

        # 4. Insert newly created document chunks missing from chunks_fts.
        cur_c_ins = conn.execute(
            """
            INSERT INTO chunks_fts (rowid, file_id, content)
            SELECT dc.id, d.file_id, dc.content
            FROM document_chunks dc
            JOIN documents d ON d.id = dc.document_id
            JOIN files f ON f.id = d.file_id
            WHERE f.scan_status = 'indexed'
              AND dc.id NOT IN (SELECT rowid FROM chunks_fts)
            """
        )
        chunks_indexed = cur_c_ins.rowcount

    return FtsSyncSummary(
        files_removed=files_removed,
        files_indexed=files_indexed,
        chunks_removed=chunks_removed,
        chunks_indexed=chunks_indexed,
    )
