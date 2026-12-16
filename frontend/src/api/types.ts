export interface HealthResponse {
  status: string;
  app_name: string;
  version: string;
  indexed_files: number;
  indexed_folders: number;
}

export interface DriveInfo {
  path: string;
  drive_type: string;
  total_bytes: number | null;
  used_bytes: number | null;
  free_bytes: number | null;
  is_accessible: boolean;
}

export interface ScanRequest {
  roots: string[];
  extract_documents?: boolean;
  sync_fts?: boolean;
  generate_embeddings?: boolean;
}

export interface ScanResponse {
  folders_scanned: number;
  files_added: number;
  files_modified: number;
  files_unchanged: number;
  files_deleted: number;
  files_indexed: number;
  errors_count: number;
  duration_seconds: number;
  documents_processed: number;
  documents_extracted: number;
  chunks_created: number;
  fts_files_indexed: number;
  fts_chunks_indexed: number;
  embeddings_created: number;
}

export interface ScanJobStatus {
  status: "idle" | "running" | "completed" | "cancelled" | "failed";
  phase: string;
  roots: string[];
  folders_scanned: number;
  files_indexed: number;
  errors_count: number;
  documents_processed: number;
  documents_total: number;
  result: ScanResponse | null;
  error: string | null;
}

export interface FolderItem {
  id: number;
  path: string;
  name: string;
  parent_id: number | null;
  last_scanned_at: string;
  direct_file_count: number;
}

export interface FileItem {
  id: number;
  folder_id: number | null;
  path: string;
  name: string;
  extension: string;
  size_bytes: number;
  mime_type: string | null;
  category: string;
  created_at: string | null;
  modified_at: string;
}

export interface FileListResponse {
  items: FileItem[];
  total_count: number;
  limit: number;
  offset: number;
}

export interface FileDetail extends FileItem {
  sha256: string | null;
  extraction_status: string | null;
  chunk_count: number;
  text_preview: string | null;
}

export interface CategoryStat {
  category: string;
  file_count: number;
  total_bytes: number;
}

export interface ExtensionStat {
  extension: string;
  file_count: number;
  total_bytes: number;
}

export interface FileStat {
  file_id: number;
  path: string;
  name: string;
  category: string;
  size_bytes: number;
  modified_at: string;
}

export interface FolderStat {
  folder_id: number;
  path: string;
  name: string;
  direct_file_count: number;
  direct_bytes: number;
  subtree_bytes: number;
}

export interface AnalyticsResponse {
  total_files: number;
  total_folders: number;
  total_bytes: number;
  cached_duplicate_wasted_bytes: number;
  by_category: CategoryStat[];
  top_extensions: ExtensionStat[];
  largest_files: FileStat[];
  oldest_files: FileStat[];
  largest_folders: FolderStat[];
}

export interface ProjectInfo {
  root_path: string;
  name: string;
  project_type: string;
  markers: string[];
  has_git: boolean;
}

export interface DuplicateGroup {
  sha256: string;
  size_bytes: number;
  wasted_bytes: number;
  files: {
    file_id: number;
    path: string;
    name: string;
    modified_at: string;
  }[];
}

export interface DuplicatesResponse {
  groups: DuplicateGroup[];
  total_groups: number;
  total_wasted_bytes: number;
}

export interface SearchHit {
  file_id: number;
  path: string;
  name: string;
  extension: string;
  category: string;
  size_bytes: number;
  modified_at: string;
  score: number;
  snippet: string | null;
  matched_in: string;
}

export interface SearchResponse {
  mode: string;
  query: string;
  total_count: number;
  limit: number;
  offset: number;
  hits: SearchHit[];
}

export interface Citation {
  source_index: number;
  file_id: number;
  path: string;
  name: string;
  category: string;
  excerpt: string;
  score: number;
}

export interface AssistantChatResponse {
  answer: string;
  citations: Citation[];
  unverified_warnings: string[];
  model: string;
  used_fallback: boolean;
  llm_available: boolean;
}

export interface AssistantStatusResponse {
  available: boolean;
  model: string;
  installed_models: string[];
}

export interface Recommendation {
  id: number;
  recommendation_type: string;
  target_path: string;
  description: string;
  reason: string;
  confidence: number;
  risks: string;
  affected_paths: string[];
  status: "pending" | "accepted" | "dismissed";
  created_at: string;
}

export interface OperationPreview {
  operation_type: "move" | "rename" | "mkdir";
  source_path: string;
  destination_path: string | null;
  valid: boolean;
  summary: string;
  error: string | null;
}

export interface OperationRecord {
  id: number;
  operation_type: string;
  source_path: string;
  destination_path: string | null;
  status: string;
  created_at: string;
  undone_at: string | null;
}

export interface RevealPathResponse {
  opened: boolean;
  path: string;
  missing: boolean;
}

export interface SafeDeleteBatchResponse {
  deleted_paths: string[];
  skipped: { path: string; reason: string }[];
}

export interface GroupedFile {
  file_id: number;
  path: string;
  name: string;
  category: string;
  size_bytes: number;
  modified_at: string;
}

export interface FileGroup {
  group_id: string;
  group_type: "topic" | "folder_category";
  title: string;
  reason: string;
  suggested_folder: string;
  total_bytes: number;
  file_count: number;
  files: GroupedFile[];
}

export interface FileGroupsResponse {
  groups: FileGroup[];
  total_groups: number;
  total_files_grouped: number;
  total_bytes_grouped: number;
}

export interface OrganizeGroupResponse {
  destination_folder: string;
  moved_paths: string[];
  operation_ids: number[];
  skipped: { path: string; reason: string }[];
}
