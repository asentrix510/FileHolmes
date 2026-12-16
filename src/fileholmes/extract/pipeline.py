"""Incremental document extraction and chunk persistence pipeline."""

from __future__ import annotations

import logging
import sqlite3
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from fileholmes.extract.base import ExtractionResult, ExtractorRegistry
from fileholmes.extract.chunker import chunk_text
from fileholmes.extract.registry import create_default_registry

logger = logging.getLogger("fileholmes.extract.pipeline")


@dataclass(slots=True)
class IngestionSummary:
    """Counts summarizing one incremental document ingestion pass."""

    processed: int = 0
    extracted: int = 0
    needs_ocr: int = 0
    unsupported: int = 0
    empty: int = 0
    failed: int = 0
    chunks_created: int = 0
    cleaned_deleted: int = 0


def ingest_documents(
    conn: sqlite3.Connection,
    *,
    registry: ExtractorRegistry | None = None,
    max_chars: int = 1000,
    overlap_chars: int = 150,
    batch_size: int = 50,
    progress_callback: Callable[[int, int], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> IngestionSummary:
    """Extract text and build chunks only for new or modified indexed files."""
    active_registry = registry or create_default_registry()
    summary = IngestionSummary()

    # Remove extracted documents whose underlying file was marked deleted.
    with conn:
        cur = conn.execute(
            """
            DELETE FROM documents
            WHERE file_id IN (SELECT id FROM files WHERE scan_status = 'deleted')
            """
        )
        summary.cleaned_deleted = cur.rowcount

    pending_rows = conn.execute(
        """
        SELECT f.id AS file_id, f.path AS path, f.modified_at AS modified_at
        FROM files f
        LEFT JOIN documents d ON d.file_id = f.id
        WHERE f.scan_status = 'indexed'
          AND (d.id IS NULL OR d.source_modified_at != f.modified_at)
        ORDER BY f.id ASC
        """
    ).fetchall()

    total_pending = len(pending_rows)
    if total_pending == 0:
        return summary

    now_iso = datetime.now(tz=UTC).isoformat()
    pending_writes: list[tuple[int, ExtractionResult, str, list]] = []

    def flush_writes() -> None:
        if not pending_writes:
            return
        with conn:
            for file_id, result, modified_at, chunks in pending_writes:
                conn.execute(
                    """
                    INSERT INTO documents (
                        file_id, extracted_text, extraction_status, error_message,
                        source_modified_at, extracted_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(file_id) DO UPDATE SET
                        extracted_text = excluded.extracted_text,
                        extraction_status = excluded.extraction_status,
                        error_message = excluded.error_message,
                        source_modified_at = excluded.source_modified_at,
                        extracted_at = excluded.extracted_at
                    """,
                    (
                        file_id,
                        result.text if result.status == "extracted" else None,
                        result.status,
                        result.error_message,
                        modified_at,
                        now_iso,
                    ),
                )
                doc_id = int(
                    conn.execute(
                        "SELECT id FROM documents WHERE file_id = ?", (file_id,)
                    ).fetchone()["id"]
                )
                conn.execute("DELETE FROM document_chunks WHERE document_id = ?", (doc_id,))
                if chunks:
                    conn.executemany(
                        """
                        INSERT INTO document_chunks (document_id, chunk_index, content, token_count)
                        VALUES (?, ?, ?, ?)
                        """,
                        [(doc_id, c.chunk_index, c.content, c.token_count) for c in chunks],
                    )
                    summary.chunks_created += len(chunks)
        pending_writes.clear()
        if progress_callback is not None:
            progress_callback(summary.processed, total_pending)

    for row in pending_rows:
        if cancel_event is not None and cancel_event.is_set():
            break

        file_id = int(row["file_id"])
        file_path = Path(str(row["path"]))
        modified_at = str(row["modified_at"])

        try:
            result = active_registry.extract(file_path)
        except Exception as exc:
            logger.warning("Unexpected extraction error on %s: %s", file_path, exc)
            result = ExtractionResult(status="failed", error_message=str(exc))

        summary.processed += 1
        if result.status == "extracted":
            summary.extracted += 1
        elif result.status == "needs_ocr":
            summary.needs_ocr += 1
        elif result.status == "unsupported":
            summary.unsupported += 1
        elif result.status == "empty":
            summary.empty += 1
        else:
            summary.failed += 1

        chunks = (
            chunk_text(result.text, max_chars=max_chars, overlap_chars=overlap_chars)
            if result.status == "extracted"
            else []
        )
        pending_writes.append((file_id, result, modified_at, chunks))
        if len(pending_writes) >= batch_size:
            flush_writes()

    flush_writes()
    return summary
