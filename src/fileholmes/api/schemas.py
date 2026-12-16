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


class ScanJobStatusResponse(BaseModel):
    status: str
    phase: str
    roots: list[str]
    folders_scanned: int
    files_indexed: int
    errors_count: int
    documents_processed: int = 0
    documents_total: int = 0
    result: ScanResponse | None = None
    error: str | None = None


class FolderItemResponse(BaseModel):
    id: int
    path: str
    name: str
    parent_id: int | None
    last_scanned_at: str
    direct_file_count: int


class FileItemResponse(BaseModel):
    id: int
    folder_id: int | None
    path: str
    name: str
    extension: str
    size_bytes: int
    mime_type: str | None
    category: str
    created_at: str | None
    modified_at: str


class FileListResponse(BaseModel):
    items: list[FileItemResponse]
    total_count: int
    limit: int
    offset: int


class FileDetailResponse(FileItemResponse):
    sha256: str | None
    extraction_status: str | None
    chunk_count: int
    text_preview: str | None


class CategoryStatResponse(BaseModel):
    category: str
    file_count: int
    total_bytes: int


class ExtensionStatResponse(BaseModel):
    extension: str
    file_count: int
    total_bytes: int


class FileStatResponse(BaseModel):
    file_id: int
    path: str
    name: str
    category: str
    size_bytes: int
    modified_at: str


class FolderStatResponse(BaseModel):
    folder_id: int
    path: str
    name: str
    direct_file_count: int
    direct_bytes: int
    subtree_bytes: int


class AnalyticsResponse(BaseModel):
    total_files: int
    total_folders: int
    total_bytes: int
    cached_duplicate_wasted_bytes: int
    by_category: list[CategoryStatResponse]
    top_extensions: list[ExtensionStatResponse]
    largest_files: list[FileStatResponse]
    oldest_files: list[FileStatResponse]
    largest_folders: list[FolderStatResponse]


class ProjectResponse(BaseModel):
    root_path: str
    name: str
    project_type: str
    markers: list[str]
    has_git: bool


class DuplicateFileResponse(BaseModel):
    file_id: int
    path: str
    name: str
    modified_at: str


class DuplicateGroupResponse(BaseModel):
    sha256: str
    size_bytes: int
    wasted_bytes: int
    files: list[DuplicateFileResponse]


class DuplicatesResponse(BaseModel):
    groups: list[DuplicateGroupResponse]
    total_groups: int
    total_wasted_bytes: int


class SearchHitResponse(BaseModel):
    file_id: int
    path: str
    name: str
    extension: str
    category: str
    size_bytes: int
    modified_at: str
    score: float
    snippet: str | None
    matched_in: str


class SearchResponse(BaseModel):
    mode: str
    query: str
    total_count: int
    limit: int
    offset: int
    hits: list[SearchHitResponse]


class AssistantChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)
    category: str | None = None
    extension: str | None = None


class CitationResponse(BaseModel):
    source_index: int
    file_id: int
    path: str
    name: str
    category: str
    excerpt: str
    score: float


class AssistantChatResponse(BaseModel):
    answer: str
    citations: list[CitationResponse]
    unverified_warnings: list[str]
    model: str
    used_fallback: bool
    llm_available: bool


class AssistantStatusResponse(BaseModel):
    available: bool
    model: str
    installed_models: list[str]


class ContextualClassificationResponse(BaseModel):
    file_id: int
    topic: str
    confidence: float
    reason: str
    used_llm: bool


class RecommendationResponse(BaseModel):
    id: int
    recommendation_type: str
    target_path: str
    description: str
    reason: str
    confidence: float
    risks: str
    affected_paths: list[str]
    status: str
    created_at: str


class RecommendationStatusRequest(BaseModel):
    status: str = Field(..., pattern="^(pending|accepted|dismissed)$")


class OperationRequest(BaseModel):
    operation_type: str = Field(..., pattern="^(move|rename|mkdir)$")
    source_path: str = Field(..., min_length=1)
    destination_path: str | None = None


class OperationPreviewResponse(BaseModel):
    operation_type: str
    source_path: str
    destination_path: str | None
    valid: bool
    summary: str
    error: str | None = None


class OperationRecordResponse(BaseModel):
    id: int
    operation_type: str
    source_path: str
    destination_path: str | None
    status: str
    created_at: str
    undone_at: str | None


class RevealPathRequest(BaseModel):
    path: str = Field(..., min_length=1)


class RevealPathResponse(BaseModel):
    opened: bool
    path: str
    missing: bool = False


class SafeDeleteRequest(BaseModel):
    path: str = Field(..., min_length=1)
    require_duplicate: bool = True


class SafeDeleteBatchRequest(BaseModel):
    paths: list[str] = Field(..., min_length=1, max_length=500)
    require_duplicate: bool = True


class SafeDeleteBatchSkipped(BaseModel):
    path: str
    reason: str


class SafeDeleteBatchResponse(BaseModel):
    deleted_paths: list[str]
    skipped: list[SafeDeleteBatchSkipped]


class GroupedFileResponse(BaseModel):
    file_id: int
    path: str
    name: str
    category: str
    size_bytes: int
    modified_at: str


class FileGroupResponse(BaseModel):
    group_id: str
    group_type: str
    title: str
    reason: str
    suggested_folder: str
    total_bytes: int
    file_count: int
    files: list[GroupedFileResponse]


class FileGroupsResponse(BaseModel):
    groups: list[FileGroupResponse]
    total_groups: int
    total_files_grouped: int
    total_bytes_grouped: int


class OrganizeGroupRequest(BaseModel):
    destination_folder: str = Field(..., min_length=1)
    paths: list[str] = Field(..., min_length=1, max_length=200)


class OrganizeGroupResponse(BaseModel):
    destination_folder: str
    moved_paths: list[str]
    operation_ids: list[int]
    skipped: list[SafeDeleteBatchSkipped]
