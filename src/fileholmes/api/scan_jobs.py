"""Non-blocking background scan job manager with live progress state and cancellation."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from fileholmes.api.schemas import ScanRequest, ScanResponse
from fileholmes.config import Settings
from fileholmes.db import FileRepository, connect_db
from fileholmes.extract import ingest_documents
from fileholmes.scanner import ScanProgress, scan_and_index
from fileholmes.search import EmbeddingProvider, index_chunk_embeddings, sync_fts_index

logger = logging.getLogger("fileholmes.api.scan_jobs")

JobStatus = Literal["idle", "running", "completed", "cancelled", "failed"]
JobPhase = Literal["idle", "scanning", "extracting", "syncing_fts", "embedding", "done"]


@dataclass(slots=True)
class ScanJobSnapshot:
    """Thread-safe snapshot of current or last background scan progress."""

    status: JobStatus = "idle"
    phase: JobPhase = "idle"
    roots: tuple[str, ...] = ()
    folders_scanned: int = 0
    files_indexed: int = 0
    errors_count: int = 0
    documents_processed: int = 0
    documents_total: int = 0
    result: ScanResponse | None = None
    error: str | None = None


class ScanJobManager:
    """Runs one background filesystem scan + ingestion job at a time without blocking FastAPI."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state = ScanJobSnapshot()
        self._cancel_event = threading.Event()

    def get_status(self) -> ScanJobSnapshot:
        with self._lock:
            return ScanJobSnapshot(
                status=self._state.status,
                phase=self._state.phase,
                roots=self._state.roots,
                folders_scanned=self._state.folders_scanned,
                files_indexed=self._state.files_indexed,
                errors_count=self._state.errors_count,
                documents_processed=self._state.documents_processed,
                documents_total=self._state.documents_total,
                result=self._state.result,
                error=self._state.error,
            )

    def request_cancel(self) -> ScanJobSnapshot:
        """Signal any active background scan job to stop cleanly."""
        self._cancel_event.set()
        return self.get_status()

    def start(
        self,
        roots: list[Path],
        payload: ScanRequest,
        settings: Settings,
        provider: EmbeddingProvider,
    ) -> ScanJobSnapshot:
        """Launch a background scan job or raise `RuntimeError` if one is already running."""
        with self._lock:
            if self._state.status == "running":
                raise RuntimeError("A scan job is already running.")
            self._cancel_event.clear()
            self._state = ScanJobSnapshot(
                status="running",
                phase="scanning",
                roots=tuple(str(r) for r in roots),
            )

        thread = threading.Thread(
            target=self._run_job,
            args=(roots, payload, settings, provider),
            daemon=True,
        )
        thread.start()
        return self.get_status()

    def _run_job(
        self,
        roots: list[Path],
        payload: ScanRequest,
        settings: Settings,
        provider: EmbeddingProvider,
    ) -> None:
        conn = connect_db(settings.resolved_db_path)
        try:
            def on_scan_progress(prog: ScanProgress) -> None:
                with self._lock:
                    self._state.folders_scanned = prog.folders_scanned
                    self._state.files_indexed = prog.files_indexed
                    self._state.errors_count = prog.errors_count

            def on_extract_progress(done: int, total: int) -> None:
                with self._lock:
                    self._state.documents_processed = done
                    self._state.documents_total = total

            repo = FileRepository(conn)
            scan_summary = scan_and_index(
                roots,
                settings,
                repo,
                progress_callback=on_scan_progress,
                cancel_event=self._cancel_event,
            )

            docs_processed = 0
            docs_extracted = 0
            chunks_created = 0
            if payload.extract_documents and not self._cancel_event.is_set():
                with self._lock:
                    self._state.phase = "extracting"
                ingest_summary = ingest_documents(
                    conn,
                    progress_callback=on_extract_progress,
                    cancel_event=self._cancel_event,
                )
                docs_processed = ingest_summary.processed
                docs_extracted = ingest_summary.extracted
                chunks_created = ingest_summary.chunks_created

            fts_files_indexed = 0
            fts_chunks_indexed = 0
            if payload.sync_fts and not self._cancel_event.is_set():
                with self._lock:
                    self._state.phase = "syncing_fts"
                fts_summary = sync_fts_index(conn)
                fts_files_indexed = fts_summary.files_indexed
                fts_chunks_indexed = fts_summary.chunks_indexed

            embeddings_created = 0
            if payload.generate_embeddings and not self._cancel_event.is_set():
                with self._lock:
                    self._state.phase = "embedding"
                emb_summary = index_chunk_embeddings(conn, provider)
                embeddings_created = emb_summary.chunks_embedded

            result = ScanResponse(
                folders_scanned=scan_summary.folders_scanned,
                files_added=scan_summary.files_added,
                files_modified=scan_summary.files_modified,
                files_unchanged=scan_summary.files_unchanged,
                files_deleted=scan_summary.files_deleted,
                files_indexed=scan_summary.files_indexed,
                errors_count=scan_summary.errors_count,
                duration_seconds=round(scan_summary.duration_seconds, 4),
                documents_processed=docs_processed,
                documents_extracted=docs_extracted,
                chunks_created=chunks_created,
                fts_files_indexed=fts_files_indexed,
                fts_chunks_indexed=fts_chunks_indexed,
                embeddings_created=embeddings_created,
            )
            with self._lock:
                self._state.status = "cancelled" if self._cancel_event.is_set() else "completed"
                self._state.phase = "done"
                self._state.folders_scanned = scan_summary.folders_scanned
                self._state.files_indexed = scan_summary.files_indexed
                self._state.errors_count = scan_summary.errors_count
                self._state.documents_processed = docs_processed
                self._state.result = result
        except Exception as exc:
            logger.exception("Background scan job failed")
            with self._lock:
                self._state.status = "failed"
                self._state.phase = "done"
                self._state.error = str(exc)
        finally:
            conn.close()
