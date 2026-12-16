"""Advisory organization recommendation engine (never mutates files automatically)."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

from fileholmes.intel.duplicates import find_duplicates

RecommendationStatus = Literal["pending", "accepted", "dismissed"]


@dataclass(frozen=True, slots=True)
class RecommendationItem:
    """Explainable advisory organization suggestion stored in SQLite."""

    id: int
    recommendation_type: str
    target_path: str
    description: str
    reason: str
    confidence: float
    risks: str
    affected_paths: tuple[str, ...]
    status: RecommendationStatus
    created_at: str


def _row_to_item(row: sqlite3.Row) -> RecommendationItem:
    affected = tuple(json.loads(str(row["affected_paths_json"])))
    return RecommendationItem(
        id=int(row["id"]),
        recommendation_type=str(row["recommendation_type"]),
        target_path=str(row["target_path"]),
        description=str(row["description"]),
        reason=str(row["reason"]),
        confidence=float(row["confidence"]),
        risks=str(row["risks"]),
        affected_paths=affected,
        status=str(row["status"]),  # type: ignore[arg-type]
        created_at=str(row["created_at"]),
    )


def _format_bytes(num_bytes: int) -> str:
    if num_bytes >= 1024 * 1024 * 1024:
        return f"{num_bytes / (1024 ** 3):.2f} GB"
    if num_bytes >= 1024 * 1024:
        return f"{num_bytes / (1024 ** 2):.2f} MB"
    if num_bytes >= 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes} B"


def generate_recommendations(
    conn: sqlite3.Connection,
    *,
    clutter_file_threshold: int = 8,
    stale_days: int = 180,
    large_file_bytes: int = 50 * 1024 * 1024,
) -> list[RecommendationItem]:
    """Analyze indexed metadata + duplicates and persist non-duplicate recommendations."""
    existing_keys = {
        (str(r["recommendation_type"]), str(r["target_path"]))
        for r in conn.execute(
            """
            SELECT recommendation_type, target_path
            FROM recommendations
            WHERE status != 'dismissed'
            """
        ).fetchall()
    }

    candidates: list[tuple[str, str, str, str, float, str, list[str]]] = []

    # 1. Duplicate file cleanup advisories (exact SHA-256 matches)
    for group in find_duplicates(conn):
        paths = [str(f.path) for f in group.files]
        target = paths[0]
        if ("duplicate_cleanup", target) in existing_keys:
            continue
        candidates.append(
            (
                "duplicate_cleanup",
                target,
                f"Review {len(paths)} exact duplicate copies of '{group.files[0].name}' "
                f"(save {_format_bytes(group.wasted_bytes)})",
                f"All {len(paths)} files share identical size ({_format_bytes(group.size_bytes)}) "
                f"and SHA-256 hash ({group.sha256[:12]}...).",
                0.98,
                "Deleting or moving a copy used by an app/project could break references; "
                "always keep at least one copy.",
                paths,
            )
        )

    # 2. Cluttered folders (many direct files spread across 3+ categories)
    clutter_rows = conn.execute(
        """
        SELECT fo.path AS folder_path, fo.name AS folder_name,
               COUNT(f.id) AS file_count,
               COUNT(DISTINCT COALESCE(f.category, 'other')) AS category_count
        FROM folders fo
        JOIN files f ON f.folder_id = fo.id
        WHERE f.scan_status = 'indexed'
        GROUP BY fo.id
        HAVING COUNT(f.id) >= ? AND COUNT(DISTINCT COALESCE(f.category, 'other')) >= 3
        ORDER BY file_count DESC
        LIMIT 10
        """,
        (clutter_file_threshold,),
    ).fetchall()

    for row in clutter_rows:
        folder_path = str(row["folder_path"])
        if ("cluttered_folder", folder_path) in existing_keys:
            continue
        file_rows = conn.execute(
            """
            SELECT f.path FROM files f
            JOIN folders fo ON fo.id = f.folder_id
            WHERE fo.path = ? AND f.scan_status = 'indexed'
            ORDER BY f.name ASC
            LIMIT 20
            """,
            (folder_path,),
        ).fetchall()
        affected = [str(r["path"]) for r in file_rows]
        candidates.append(
            (
                "cluttered_folder",
                folder_path,
                f"Organize cluttered folder '{row['folder_name']}' "
                f"({row['file_count']} files across {row['category_count']} categories)",
                f"Contains {row['file_count']} ungrouped files spanning {row['category_count']} "
                "distinct file categories.",
                0.82,
                "Moving files from working folders may require updating shortcuts or scripts.",
                affected,
            )
        )

    # 3. Large stale/forgotten files
    cutoff_iso = (datetime.now(tz=UTC) - timedelta(days=stale_days)).isoformat()
    stale_rows = conn.execute(
        """
        SELECT path, name, size, modified_at
        FROM files
        WHERE scan_status = 'indexed'
          AND size >= ?
          AND modified_at <= ?
        ORDER BY size DESC
        LIMIT 10
        """,
        (large_file_bytes, cutoff_iso),
    ).fetchall()

    for row in stale_rows:
        file_path = str(row["path"])
        if ("stale_large_file", file_path) in existing_keys:
            continue
        size_val = int(row["size"])
        candidates.append(
            (
                "stale_large_file",
                file_path,
                f"Review large forgotten file '{row['name']}' ({_format_bytes(size_val)})",
                f"Consumes {_format_bytes(size_val)} and has not been modified since "
                f"{str(row['modified_at'])[:10]} (over {stale_days} days ago).",
                0.76,
                "Old installers or backups may be needed for recovery; inspect before archiving.",
                [file_path],
            )
        )

    now_iso = datetime.now(tz=UTC).isoformat()
    if candidates:
        with conn:
            conn.executemany(
                """
                INSERT INTO recommendations (
                    recommendation_type, target_path, description, reason,
                    confidence, risks, affected_paths_json, status, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                """,
                [
                    (rec_type, target, desc, reason, conf, risks, json.dumps(affected), now_iso)
                    for rec_type, target, desc, reason, conf, risks, affected in candidates
                ],
            )

    return list_recommendations(conn)


def list_recommendations(
    conn: sqlite3.Connection, *, status: RecommendationStatus | None = None
) -> list[RecommendationItem]:
    """List saved recommendations ordered by status and confidence."""
    if status is None:
        rows = conn.execute(
            "SELECT * FROM recommendations ORDER BY status ASC, confidence DESC, id DESC"
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM recommendations WHERE status = ? ORDER BY confidence DESC, id DESC",
            (status,),
        ).fetchall()
    return [_row_to_item(r) for r in rows]


def update_recommendation_status(
    conn: sqlite3.Connection, rec_id: int, status: RecommendationStatus
) -> RecommendationItem | None:
    """Update a recommendation's status (`accepted` or `dismissed`)."""
    with conn:
        cur = conn.execute(
            "UPDATE recommendations SET status = ? WHERE id = ?",
            (status, rec_id),
        )
    if cur.rowcount == 0:
        return None
    row = conn.execute("SELECT * FROM recommendations WHERE id = ?", (rec_id,)).fetchone()
    return _row_to_item(row) if row is not None else None
