"""End-to-end Milestone 1/2 pipeline wiring filesystem traversal to incremental SQLite sync."""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from fileholmes.config import Settings
from fileholmes.db.repository import FileRepository
from fileholmes.scanner.metadata import FileMetadata, extract_metadata
from fileholmes.scanner.walker import (
    DiscoveredFile,
    DiscoveredFolder,
    ScanError,
    walk_roots,
)


@dataclass(slots=True)
class ScanProgress:
    """Snapshot passed to progress callbacks during a scan."""

    folders_scanned: int
    files_indexed: int
    errors_count: int


@dataclass(slots=True)
class ScanSummary:
    """Summary metrics returned after a filesystem scan finishes."""

    folders_scanned: int = 0
    files_added: int = 0
    files_modified: int = 0
    files_unchanged: int = 0
    files_deleted: int = 0
    files_indexed: int = 0
    errors_count: int = 0
    duration_seconds: float = 0.0
    errors: list[ScanError] = field(default_factory=list)


def _is_under_errored_dir(file_path: str, errored_prefixes: tuple[str, ...]) -> bool:
    """Return True when a previously known path lives inside a folder that errored this scan."""
    return any(file_path == prefix or file_path.startswith(prefix) for prefix in errored_prefixes)


def scan_and_index(
    roots: Sequence[Path],
    settings: Settings,
    repository: FileRepository,
    progress_callback: Callable[[ScanProgress], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> ScanSummary:
    """Incrementally traverse `roots`, skipping unchanged files and marking deleted ones."""
    start = time.perf_counter()
    batch_size = settings.scan_batch_size

    existing_snapshot = repository.get_snapshot_for_roots(roots)
    seen_paths: set[str] = set()
    errored_dirs: list[str] = []

    folder_batch: list[DiscoveredFolder] = []
    file_batch: list[FileMetadata] = []
    summary = ScanSummary()

    def flush_batches() -> None:
        # Always persist folders first so files resolve valid parent `folder_id` values.
        if folder_batch:
            repository.upsert_folders(folder_batch)
            folder_batch.clear()
        if file_batch:
            repository.upsert_files(file_batch)
            file_batch.clear()
        if progress_callback is not None:
            progress_callback(
                ScanProgress(
                    folders_scanned=summary.folders_scanned,
                    files_indexed=summary.files_indexed,
                    errors_count=summary.errors_count,
                )
            )

    for event in walk_roots(roots, settings):
        if cancel_event is not None and cancel_event.is_set():
            break
        if isinstance(event, DiscoveredFolder):
            folder_batch.append(event)
            summary.folders_scanned += 1
            if len(folder_batch) >= batch_size:
                flush_batches()
        elif isinstance(event, DiscoveredFile):
            path_str = str(event.path)
            seen_paths.add(path_str)

            size = event.stat_result.st_size
            modified_iso = datetime.fromtimestamp(event.stat_result.st_mtime, tz=UTC).isoformat()
            previous = existing_snapshot.get(path_str)

            if previous is not None and previous == (size, modified_iso, "indexed"):
                summary.files_unchanged += 1
                continue

            if previous is None:
                summary.files_added += 1
            else:
                summary.files_modified += 1

            file_batch.append(extract_metadata(event))
            summary.files_indexed += 1
            if len(file_batch) >= batch_size:
                flush_batches()
        elif isinstance(event, ScanError):
            summary.errors_count += 1
            summary.errors.append(event)
            err_str = str(event.path)
            errored_dirs.append(err_str if err_str.endswith(os.sep) else f"{err_str}{os.sep}")

    flush_batches()

    # Only mark deletions if the scan completed without cancellation.
    if cancel_event is None or not cancel_event.is_set():
        errored_prefixes = tuple(errored_dirs)
        deleted_paths = [
            path
            for path, (_, _, status) in existing_snapshot.items()
            if status == "indexed"
            and path not in seen_paths
            and not _is_under_errored_dir(path, errored_prefixes)
        ]
        if deleted_paths:
            summary.files_deleted = repository.mark_files_deleted(deleted_paths)

    summary.duration_seconds = time.perf_counter() - start
    return summary
