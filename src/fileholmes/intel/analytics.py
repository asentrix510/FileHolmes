"""Deterministic SQL-based storage analytics over the indexed filesystem."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CategoryBreakdown:
    category: str
    file_count: int
    total_bytes: int


@dataclass(frozen=True, slots=True)
class ExtensionBreakdown:
    extension: str
    file_count: int
    total_bytes: int


@dataclass(frozen=True, slots=True)
class FileStatItem:
    file_id: int
    path: str
    name: str
    category: str
    size_bytes: int
    modified_at: str


@dataclass(frozen=True, slots=True)
class FolderBreakdown:
    folder_id: int
    path: str
    name: str
    direct_file_count: int
    direct_bytes: int
    subtree_bytes: int


@dataclass(frozen=True, slots=True)
class StorageSummary:
    total_files: int
    total_folders: int
    total_bytes: int
    cached_duplicate_wasted_bytes: int
    by_category: tuple[CategoryBreakdown, ...]
    top_extensions: tuple[ExtensionBreakdown, ...]
    largest_files: tuple[FileStatItem, ...]
    oldest_files: tuple[FileStatItem, ...]
    largest_folders: tuple[FolderBreakdown, ...]


def get_storage_summary(conn: sqlite3.Connection, *, top_n: int = 10) -> StorageSummary:
    """Compute storage metrics and rankings using SQL aggregation queries."""
    totals = conn.execute(
        """
        SELECT
            COUNT(*) AS total_files,
            COALESCE(SUM(size), 0) AS total_bytes
        FROM files
        WHERE scan_status = 'indexed'
        """
    ).fetchone()
    total_folders = int(conn.execute("SELECT COUNT(*) AS cnt FROM folders").fetchone()["cnt"])

    dup_row = conn.execute(
        """
        SELECT COALESCE(SUM(wasted), 0) AS wasted_bytes
        FROM (
            SELECT size * (COUNT(*) - 1) AS wasted
            FROM files
            WHERE scan_status = 'indexed' AND sha256 IS NOT NULL AND size > 0
            GROUP BY size, sha256
            HAVING COUNT(*) > 1
        )
        """
    ).fetchone()

    cat_rows = conn.execute(
        """
        SELECT
            COALESCE(category, 'other') AS category,
            COUNT(*) AS file_count,
            COALESCE(SUM(size), 0) AS total_bytes
        FROM files
        WHERE scan_status = 'indexed'
        GROUP BY COALESCE(category, 'other')
        ORDER BY total_bytes DESC, file_count DESC
        """
    ).fetchall()

    ext_rows = conn.execute(
        """
        SELECT
            CASE WHEN extension = '' THEN '(no extension)' ELSE extension END AS ext,
            COUNT(*) AS file_count,
            COALESCE(SUM(size), 0) AS total_bytes
        FROM files
        WHERE scan_status = 'indexed'
        GROUP BY ext
        ORDER BY total_bytes DESC, file_count DESC
        LIMIT ?
        """,
        (top_n,),
    ).fetchall()

    largest_file_rows = conn.execute(
        """
        SELECT id, path, name, COALESCE(category, 'other') AS category, size, modified_at
        FROM files
        WHERE scan_status = 'indexed'
        ORDER BY size DESC, path ASC
        LIMIT ?
        """,
        (top_n,),
    ).fetchall()

    oldest_file_rows = conn.execute(
        """
        SELECT id, path, name, COALESCE(category, 'other') AS category, size, modified_at
        FROM files
        WHERE scan_status = 'indexed'
        ORDER BY modified_at ASC, path ASC
        LIMIT ?
        """,
        (top_n,),
    ).fetchall()

    # Find top-N largest direct folders first (O(files)), then roll up subtrees only for those N.
    top_folder_rows = conn.execute(
        """
        SELECT
            fo.id AS folder_id,
            fo.path AS path,
            fo.name AS name,
            COUNT(f.id) AS direct_file_count,
            COALESCE(SUM(f.size), 0) AS direct_bytes
        FROM files f
        JOIN folders fo ON fo.id = f.folder_id
        WHERE f.scan_status = 'indexed' AND f.folder_id IS NOT NULL
        GROUP BY f.folder_id
        HAVING direct_bytes > 0
        ORDER BY direct_bytes DESC, fo.path ASC
        LIMIT ?
        """,
        (top_n,),
    ).fetchall()

    largest_folders: list[FolderBreakdown] = []
    for row in top_folder_rows:
        fid = int(row["folder_id"])
        sub_row = conn.execute(
            """
            WITH RECURSIVE subtree(id) AS (
                SELECT ?
                UNION ALL
                SELECT fo.id FROM folders fo
                JOIN subtree s ON fo.parent_id = s.id
            )
            SELECT COALESCE(SUM(f.size), 0) AS subtree_bytes
            FROM files f
            WHERE f.scan_status = 'indexed'
              AND f.folder_id IN (SELECT id FROM subtree)
            """,
            (fid,),
        ).fetchone()
        largest_folders.append(
            FolderBreakdown(
                folder_id=fid,
                path=str(row["path"]),
                name=str(row["name"]),
                direct_file_count=int(row["direct_file_count"]),
                direct_bytes=int(row["direct_bytes"]),
                subtree_bytes=int(sub_row["subtree_bytes"]),
            )
        )

    return StorageSummary(
        total_files=int(totals["total_files"]),
        total_folders=total_folders,
        total_bytes=int(totals["total_bytes"]),
        cached_duplicate_wasted_bytes=int(dup_row["wasted_bytes"]),
        by_category=tuple(
            CategoryBreakdown(
                category=str(r["category"]),
                file_count=int(r["file_count"]),
                total_bytes=int(r["total_bytes"]),
            )
            for r in cat_rows
        ),
        top_extensions=tuple(
            ExtensionBreakdown(
                extension=str(r["ext"]),
                file_count=int(r["file_count"]),
                total_bytes=int(r["total_bytes"]),
            )
            for r in ext_rows
        ),
        largest_files=tuple(_to_file_stat(r) for r in largest_file_rows),
        oldest_files=tuple(_to_file_stat(r) for r in oldest_file_rows),
        largest_folders=tuple(largest_folders),
    )


def _to_file_stat(row: sqlite3.Row) -> FileStatItem:
    return FileStatItem(
        file_id=int(row["id"]),
        path=str(row["path"]),
        name=str(row["name"]),
        category=str(row["category"]),
        size_bytes=int(row["size"]),
        modified_at=str(row["modified_at"]),
    )
