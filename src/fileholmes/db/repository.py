"""Batched SQLite persistence for discovered folders and file metadata."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fileholmes.scanner.metadata import FileMetadata
    from fileholmes.scanner.walker import DiscoveredFolder

_UPSERT_FOLDER_SQL = """
INSERT INTO folders (path, name, parent_id, has_git, last_scanned_at)
VALUES (?, ?, ?, ?, ?)
ON CONFLICT(path) DO UPDATE SET
    name = excluded.name,
    parent_id = excluded.parent_id,
    has_git = excluded.has_git,
    last_scanned_at = excluded.last_scanned_at
"""

_UPSERT_FILE_SQL = """
INSERT INTO files (
    folder_id, path, name, extension, size, mime_type, category,
    created_at, modified_at, indexed_at, scan_status
)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'indexed')
ON CONFLICT(path) DO UPDATE SET
    folder_id = excluded.folder_id,
    name = excluded.name,
    extension = excluded.extension,
    size = excluded.size,
    mime_type = excluded.mime_type,
    category = excluded.category,
    created_at = excluded.created_at,
    modified_at = excluded.modified_at,
    indexed_at = excluded.indexed_at,
    scan_status = 'indexed',
    sha256 = CASE
        WHEN files.size != excluded.size OR files.modified_at != excluded.modified_at
        THEN NULL
        ELSE files.sha256
    END
"""


class FileRepository:
    """Repository providing batched transactional upserts and lookups."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._folder_id_cache: dict[str, int] = {}

    def _resolve_folder_id(self, path_str: str | None) -> int | None:
        if path_str is None:
            return None
        cached = self._folder_id_cache.get(path_str)
        if cached is not None:
            return cached
        row = self._conn.execute("SELECT id FROM folders WHERE path = ?", (path_str,)).fetchone()
        if row is None:
            return None
        folder_id = int(row["id"])
        self._folder_id_cache[path_str] = folder_id
        return folder_id

    def upsert_folders(
        self, folders: Sequence[DiscoveredFolder], scanned_at: datetime | None = None
    ) -> int:
        """Upsert a batch of folders in a single transaction, returning count."""
        if not folders:
            return 0
        ts = (scanned_at or datetime.now(tz=UTC)).isoformat()
        with self._conn:
            for folder in folders:
                path_str = str(folder.path)
                parent_str = str(folder.parent_path) if folder.parent_path is not None else None
                parent_id = self._resolve_folder_id(parent_str)
                self._conn.execute(
                    _UPSERT_FOLDER_SQL,
                    (path_str, folder.name, parent_id, 1 if folder.has_git else 0, ts),
                )
                row = self._conn.execute(
                    "SELECT id FROM folders WHERE path = ?", (path_str,)
                ).fetchone()
                if row is not None:
                    self._folder_id_cache[path_str] = int(row["id"])
        return len(folders)

    def upsert_files(
        self, files: Sequence[FileMetadata], indexed_at: datetime | None = None
    ) -> int:
        """Upsert a batch of file metadata rows in a single transaction."""
        if not files:
            return 0
        ts = (indexed_at or datetime.now(tz=UTC)).isoformat()
        rows = [
            (
                self._resolve_folder_id(str(item.parent_path)),
                str(item.path),
                item.name,
                item.extension,
                item.size_bytes,
                item.mime_type,
                item.category,
                item.created_at.isoformat() if item.created_at is not None else None,
                item.modified_at.isoformat(),
                ts,
            )
            for item in files
        ]
        with self._conn:
            self._conn.executemany(_UPSERT_FILE_SQL, rows)
        return len(rows)

    def count_folders(self) -> int:
        """Return total indexed folder count."""
        row = self._conn.execute("SELECT COUNT(*) AS cnt FROM folders").fetchone()
        return int(row["cnt"])

    def count_files(self, status: str | None = "indexed") -> int:
        """Return file count, defaulting to active (`indexed`) files."""
        if status is None:
            row = self._conn.execute("SELECT COUNT(*) AS cnt FROM files").fetchone()
        else:
            row = self._conn.execute(
                "SELECT COUNT(*) AS cnt FROM files WHERE scan_status = ?", (status,)
            ).fetchone()
        return int(row["cnt"])

    def get_file_by_path(self, path: str) -> sqlite3.Row | None:
        """Fetch a single indexed file row by exact path."""
        return self._conn.execute("SELECT * FROM files WHERE path = ?", (path,)).fetchone()

    def get_snapshot_for_roots(
        self, roots: Sequence[Path]
    ) -> dict[str, tuple[int, str, str]]:
        """Return `{path: (size, modified_at, scan_status)}` for files under `roots`."""
        snapshot: dict[str, tuple[int, str, str]] = {}
        for root in roots:
            norm_root = str(root.expanduser().resolve())
            prefix = norm_root if norm_root.endswith(os.sep) else f"{norm_root}{os.sep}"
            rows = self._conn.execute(
                """
                SELECT path, size, modified_at, scan_status
                FROM files
                WHERE path = ? OR substr(path, 1, ?) = ?
                """,
                (norm_root, len(prefix), prefix),
            ).fetchall()
            for row in rows:
                snapshot[str(row["path"])] = (
                    int(row["size"]),
                    str(row["modified_at"]),
                    str(row["scan_status"]),
                )
        return snapshot

    def mark_files_deleted(self, paths: Sequence[str]) -> int:
        """Mark missing files as `deleted` without removing historical rows."""
        if not paths:
            return 0
        with self._conn:
            self._conn.executemany(
                "UPDATE files SET scan_status = 'deleted' WHERE path = ?",
                [(p,) for p in paths],
            )
        return len(paths)
