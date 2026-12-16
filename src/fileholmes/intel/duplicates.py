"""Size-grouped exact duplicate file detection using cached SHA-256 hashes."""

from __future__ import annotations

import logging
import sqlite3
import threading
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from fileholmes.intel.hasher import DEFAULT_CHUNK_SIZE, compute_sha256

logger = logging.getLogger("fileholmes.intel.duplicates")

# Serialize concurrent duplicate scans so multiple tabs do not hash the same files in parallel.
_DUPLICATE_SCAN_LOCK = threading.Lock()


@dataclass(frozen=True, slots=True)
class DuplicateFile:
    """Metadata for a single file inside a duplicate group."""

    file_id: int
    path: Path
    name: str
    modified_at: str


@dataclass(frozen=True, slots=True)
class DuplicateGroup:
    """Group of two or more files sharing identical size and SHA-256 content."""

    sha256: str
    size_bytes: int
    files: tuple[DuplicateFile, ...]

    @property
    def wasted_bytes(self) -> int:
        """Bytes recoverable if only one copy were kept (never auto-deleted)."""
        return self.size_bytes * max(0, len(self.files) - 1)


def find_duplicates(
    conn: sqlite3.Connection,
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    include_empty: bool = False,
) -> list[DuplicateGroup]:
    """Identify exact duplicate files using two-phase filtering: size first, then SHA-256."""
    with _DUPLICATE_SCAN_LOCK:
        return _find_duplicates_locked(
            conn,
            chunk_size=chunk_size,
            include_empty=include_empty,
        )


def _find_duplicates_locked(
    conn: sqlite3.Connection,
    *,
    chunk_size: int,
    include_empty: bool,
) -> list[DuplicateGroup]:
    min_size = 0 if include_empty else 1

    # Phase 1: Only look at sizes shared by 2+ indexed files.
    candidate_rows = conn.execute(
        """
        SELECT id, path, name, size, modified_at, sha256
        FROM files
        WHERE scan_status = 'indexed'
          AND size >= ?
          AND size IN (
              SELECT size
              FROM files
              WHERE scan_status = 'indexed' AND size >= ?
              GROUP BY size
              HAVING COUNT(*) > 1
          )
        ORDER BY size DESC, path ASC
        """,
        (min_size, min_size),
    ).fetchall()

    if not candidate_rows:
        return []

    # Phase 2: Hash candidates lacking cached sha256 and persist in small batches.
    newly_hashed: list[tuple[str, int]] = []
    grouped: dict[tuple[int, str], list[DuplicateFile]] = defaultdict(list)

    def flush_hashes() -> None:
        if not newly_hashed:
            return
        with conn:
            conn.executemany("UPDATE files SET sha256 = ? WHERE id = ?", newly_hashed)
        newly_hashed.clear()

    for row in candidate_rows:
        file_id = int(row["id"])
        file_path = Path(row["path"])
        size = int(row["size"])
        digest: str | None = row["sha256"]

        if digest is None:
            try:
                digest = compute_sha256(file_path, chunk_size=chunk_size)
                newly_hashed.append((digest, file_id))
                if len(newly_hashed) >= 200:
                    flush_hashes()
            except OSError as exc:
                logger.warning("Skipping unreadable candidate %s: %s", file_path, exc)
                continue

        grouped[(size, digest)].append(
            DuplicateFile(
                file_id=file_id,
                path=file_path,
                name=str(row["name"]),
                modified_at=str(row["modified_at"]),
            )
        )

    flush_hashes()

    groups = [
        DuplicateGroup(sha256=digest, size_bytes=size, files=tuple(items))
        for (size, digest), items in grouped.items()
        if len(items) > 1
    ]
    groups.sort(key=lambda g: g.wasted_bytes, reverse=True)
    return groups
