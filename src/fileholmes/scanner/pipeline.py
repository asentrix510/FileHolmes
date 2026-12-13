"""End-to-end Milestone 1 pipeline wiring filesystem traversal to SQLite persistence."""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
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
    files_indexed: int = 0
    errors_count: int = 0
    duration_seconds: float = 0.0
    errors: list[ScanError] = field(default_factory=list)


def scan_and_index(
    roots: Sequence[Path],
    settings: Settings,
    repository: FileRepository,
    progress_callback: Callable[[ScanProgress], None] | None = None,
) -> ScanSummary:
    """Traverse `roots`, extract stat metadata, and batch-upsert into SQLite."""
    start = time.perf_counter()
    batch_size = settings.scan_batch_size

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
        if isinstance(event, DiscoveredFolder):
            folder_batch.append(event)
            summary.folders_scanned += 1
            if len(folder_batch) >= batch_size:
                flush_batches()
        elif isinstance(event, DiscoveredFile):
            file_batch.append(extract_metadata(event))
            summary.files_indexed += 1
            if len(file_batch) >= batch_size:
                flush_batches()
        elif isinstance(event, ScanError):
            summary.errors_count += 1
            summary.errors.append(event)

    flush_batches()
    summary.duration_seconds = time.perf_counter() - start
    return summary
