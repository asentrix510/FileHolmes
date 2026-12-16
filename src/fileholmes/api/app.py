"""FastAPI application factory, lifespan management, and core system routes."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware

from fileholmes import __version__
from fileholmes.api.deps import DbDep, EmbeddingProviderDep, SettingsDep
from fileholmes.api.routes_assistant import router as assistant_router
from fileholmes.api.routes_intel import router as intel_router
from fileholmes.api.routes_ops import router as ops_router
from fileholmes.api.routes_search import router as search_router
from fileholmes.api.scan_jobs import ScanJobManager
from fileholmes.api.schemas import (
    DriveResponse,
    HealthResponse,
    ScanJobStatusResponse,
    ScanRequest,
    ScanResponse,
)
from fileholmes.config import Settings, get_settings
from fileholmes.db import FileRepository, connect_db, initialize_schema
from fileholmes.extract import ingest_documents
from fileholmes.llm import LLMProvider, OllamaClient
from fileholmes.logging_config import configure_logging
from fileholmes.scanner import discover_drives, scan_and_index
from fileholmes.search import (
    EmbeddingProvider,
    SentenceTransformerProvider,
    index_chunk_embeddings,
    sync_fts_index,
)


def _close_logging_handlers() -> None:
    logger = logging.getLogger("fileholmes")
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()


def create_app(
    settings: Settings | None = None,
    *,
    embedding_provider: EmbeddingProvider | None = None,
    llm_provider: LLMProvider | None = None,
    enable_file_logging: bool = True,
) -> FastAPI:
    """Create and configure the FileHolmes FastAPI application."""
    active_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging(active_settings, enable_file_logging=enable_file_logging)
        app.state.settings = active_settings
        app.state.embedding_provider = embedding_provider or SentenceTransformerProvider()
        app.state.scan_jobs = ScanJobManager()
        app.state.llm_provider = llm_provider or OllamaClient(
            base_url=active_settings.ollama_base_url,
            model=active_settings.ollama_model,
            timeout_seconds=active_settings.ollama_timeout_seconds,
        )

        init_conn = connect_db(active_settings.resolved_db_path)
        try:
            initialize_schema(init_conn)
        finally:
            init_conn.close()

        try:
            yield
        finally:
            _close_logging_handlers()

    app = FastAPI(
        title=active_settings.app_name,
        version=__version__,
        description="Local-first AI-assisted file intelligence API",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["*"],
    )

    @app.get("/api/health", response_model=HealthResponse, tags=["system"])
    def health(
        app_settings: SettingsDep,
        conn: DbDep,
    ) -> HealthResponse:
        repo = FileRepository(conn)
        return HealthResponse(
            status="ok",
            app_name=app_settings.app_name,
            version=__version__,
            indexed_files=repo.count_files(status="indexed"),
            indexed_folders=repo.count_folders(),
        )

    @app.get("/api/drives", response_model=list[DriveResponse], tags=["scanner"])
    def list_drives() -> list[DriveResponse]:
        return [
            DriveResponse(
                path=str(d.path),
                drive_type=d.drive_type,
                total_bytes=d.total_bytes,
                used_bytes=d.used_bytes,
                free_bytes=d.free_bytes,
                is_accessible=d.is_accessible,
            )
            for d in discover_drives()
        ]

    @app.post("/api/scan", response_model=ScanResponse, tags=["scanner"])
    def trigger_scan(
        payload: ScanRequest,
        app_settings: SettingsDep,
        conn: DbDep,
        provider: EmbeddingProviderDep,
    ) -> ScanResponse:
        resolved_roots: list[Path] = []
        for raw_root in payload.roots:
            root_path = Path(raw_root).expanduser().resolve()
            if not root_path.exists() or not root_path.is_dir():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Scan root does not exist or is not a directory: {raw_root}",
                )
            resolved_roots.append(root_path)

        repo = FileRepository(conn)
        scan_summary = scan_and_index(resolved_roots, app_settings, repo)

        docs_processed = 0
        docs_extracted = 0
        chunks_created = 0
        if payload.extract_documents:
            ingest_summary = ingest_documents(conn)
            docs_processed = ingest_summary.processed
            docs_extracted = ingest_summary.extracted
            chunks_created = ingest_summary.chunks_created

        fts_files_indexed = 0
        fts_chunks_indexed = 0
        if payload.sync_fts:
            fts_summary = sync_fts_index(conn)
            fts_files_indexed = fts_summary.files_indexed
            fts_chunks_indexed = fts_summary.chunks_indexed

        embeddings_created = 0
        if payload.generate_embeddings:
            emb_summary = index_chunk_embeddings(conn, provider)
            embeddings_created = emb_summary.chunks_embedded

        return ScanResponse(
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

    @app.post("/api/scan/start", response_model=ScanJobStatusResponse, tags=["scanner"])
    def start_background_scan(
        payload: ScanRequest,
        request: Request,
        app_settings: SettingsDep,
        provider: EmbeddingProviderDep,
    ) -> ScanJobStatusResponse:
        resolved_roots: list[Path] = []
        for raw_root in payload.roots:
            root_path = Path(raw_root).expanduser().resolve()
            if not root_path.exists() or not root_path.is_dir():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Scan root does not exist or is not a directory: {raw_root}",
                )
            resolved_roots.append(root_path)

        manager: ScanJobManager = request.app.state.scan_jobs
        try:
            snap = manager.start(resolved_roots, payload, app_settings, provider)
        except RuntimeError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

        return ScanJobStatusResponse(
            status=snap.status,
            phase=snap.phase,
            roots=list(snap.roots),
            folders_scanned=snap.folders_scanned,
            files_indexed=snap.files_indexed,
            errors_count=snap.errors_count,
            documents_processed=snap.documents_processed,
            documents_total=snap.documents_total,
            result=snap.result,
            error=snap.error,
        )

    @app.get("/api/scan/status", response_model=ScanJobStatusResponse, tags=["scanner"])
    async def get_scan_status(request: Request) -> ScanJobStatusResponse:
        manager: ScanJobManager = request.app.state.scan_jobs
        snap = manager.get_status()
        return ScanJobStatusResponse(
            status=snap.status,
            phase=snap.phase,
            roots=list(snap.roots),
            folders_scanned=snap.folders_scanned,
            files_indexed=snap.files_indexed,
            errors_count=snap.errors_count,
            documents_processed=snap.documents_processed,
            documents_total=snap.documents_total,
            result=snap.result,
            error=snap.error,
        )

    @app.post("/api/scan/stop", response_model=ScanJobStatusResponse, tags=["scanner"])
    async def stop_scan(request: Request) -> ScanJobStatusResponse:
        manager: ScanJobManager = request.app.state.scan_jobs
        snap = manager.request_cancel()
        return ScanJobStatusResponse(
            status=snap.status,
            phase=snap.phase,
            roots=list(snap.roots),
            folders_scanned=snap.folders_scanned,
            files_indexed=snap.files_indexed,
            errors_count=snap.errors_count,
            documents_processed=snap.documents_processed,
            documents_total=snap.documents_total,
            result=snap.result,
            error=snap.error,
        )

    app.include_router(intel_router)
    app.include_router(search_router)
    app.include_router(assistant_router)
    app.include_router(ops_router)

    return app
