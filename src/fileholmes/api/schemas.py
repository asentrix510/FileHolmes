"""Pydantic request and response schemas for FileHolmes REST endpoints."""

from __future__ import annotations

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    indexed_files: int
    indexed_folders: int


class DriveResponse(BaseModel):
    path: str
    drive_type: str
    total_bytes: int | None
    used_bytes: int | None
    free_bytes: int | None
    is_accessible: bool


class ScanRequest(BaseModel):
    roots: list[str] = Field(..., min_length=1)
    extract_documents: bool = True
    sync_fts: bool = True
    generate_embeddings: bool = False


class ScanResponse(BaseModel):
    folders_scanned: int
    files_added: int
    files_modified: int
    files_unchanged: int
    files_deleted: int
    files_indexed: int
    errors_count: int
    duration_seconds: float
    documents_processed: int = 0
    documents_extracted: int = 0
    chunks_created: int = 0
    fts_files_indexed: int = 0
    fts_chunks_indexed: int = 0
    embeddings_created: int = 0
