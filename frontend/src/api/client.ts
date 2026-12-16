import type {
  AnalyticsResponse,
  AssistantChatResponse,
  AssistantStatusResponse,
  DriveInfo,
  DuplicatesResponse,
  FileDetail,
  FileGroupsResponse,
  FileListResponse,
  FolderItem,
  HealthResponse,
  OperationPreview,
  OperationRecord,
  OrganizeGroupResponse,
  ProjectInfo,
  Recommendation,
  RevealPathResponse,
  SafeDeleteBatchResponse,
  ScanJobStatus,
  ScanRequest,
  ScanResponse,
  SearchResponse,
} from "./types";

const BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = (await res.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // keep statusText fallback
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

export const api = {
  health: (signal?: AbortSignal) => requestJson<HealthResponse>("/api/health", { signal }),
  drives: (signal?: AbortSignal) => requestJson<DriveInfo[]>("/api/drives", { signal }),
  scan: (payload: ScanRequest) =>
    requestJson<ScanResponse>("/api/scan", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  startScan: (payload: ScanRequest) =>
    requestJson<ScanJobStatus>("/api/scan/start", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  scanStatus: () => requestJson<ScanJobStatus>("/api/scan/status"),
  stopScan: () => requestJson<ScanJobStatus>("/api/scan/stop", { method: "POST" }),
  folders: (parentId?: number | null) => {
    const qs = parentId != null ? `?parent_id=${parentId}` : "";
    return requestJson<FolderItem[]>(`/api/folders${qs}`);
  },
  files: (params: {
    folder_id?: number;
    category?: string;
    extension?: string;
    limit?: number;
    offset?: number;
  }) => {
    const sp = new URLSearchParams();
    if (params.folder_id != null) sp.set("folder_id", String(params.folder_id));
    if (params.category) sp.set("category", params.category);
    if (params.extension) sp.set("extension", params.extension);
    if (params.limit != null) sp.set("limit", String(params.limit));
    if (params.offset != null) sp.set("offset", String(params.offset));
    return requestJson<FileListResponse>(`/api/files?${sp.toString()}`);
  },
  fileDetail: (fileId: number) => requestJson<FileDetail>(`/api/files/${fileId}`),
  analytics: (topN = 10, signal?: AbortSignal) =>
    requestJson<AnalyticsResponse>(`/api/analytics?top_n=${topN}`, { signal }),
  projects: (signal?: AbortSignal) => requestJson<ProjectInfo[]>("/api/projects", { signal }),
  duplicates: (includeEmpty = false, signal?: AbortSignal) =>
    requestJson<DuplicatesResponse>(`/api/duplicates?include_empty=${includeEmpty}`, { signal }),
  search: (params: {
    q: string;
    mode: "keyword" | "semantic" | "hybrid";
    category?: string;
    extension?: string;
    limit?: number;
    offset?: number;
  }) => {
    const sp = new URLSearchParams({
      q: params.q,
      mode: params.mode,
      limit: String(params.limit ?? 20),
      offset: String(params.offset ?? 0),
    });
    if (params.category) sp.set("category", params.category);
    if (params.extension) sp.set("extension", params.extension);
    return requestJson<SearchResponse>(`/api/search?${sp.toString()}`);
  },
  assistantStatus: () => requestJson<AssistantStatusResponse>("/api/assistant/status"),
  assistantChat: (question: string, topK = 5) =>
    requestJson<AssistantChatResponse>("/api/assistant/chat", {
      method: "POST",
      body: JSON.stringify({ question, top_k: topK }),
    }),
  recommendations: () => requestJson<Recommendation[]>("/api/recommendations"),
  generateRecommendations: () =>
    requestJson<Recommendation[]>("/api/recommendations/generate", { method: "POST" }),
  updateRecommendationStatus: (id: number, status: "pending" | "accepted" | "dismissed") =>
    requestJson<Recommendation>(`/api/recommendations/${id}/status`, {
      method: "POST",
      body: JSON.stringify({ status }),
    }),
  previewOp: (
    operation_type: "move" | "rename" | "mkdir",
    source_path: string,
    destination_path?: string
  ) =>
    requestJson<OperationPreview>("/api/ops/preview", {
      method: "POST",
      body: JSON.stringify({
        operation_type,
        source_path,
        destination_path: destination_path || null,
      }),
    }),
  executeOp: (
    operation_type: "move" | "rename" | "mkdir",
    source_path: string,
    destination_path?: string
  ) =>
    requestJson<OperationRecord>("/api/ops/execute", {
      method: "POST",
      body: JSON.stringify({
        operation_type,
        source_path,
        destination_path: destination_path || null,
      }),
    }),
  undoOp: (opId: number) =>
    requestJson<OperationRecord>(`/api/ops/undo/${opId}`, { method: "POST" }),
  opsHistory: () => requestJson<OperationRecord[]>("/api/ops/history"),
  revealPath: (path: string) =>
    requestJson<RevealPathResponse>("/api/ops/reveal", {
      method: "POST",
      body: JSON.stringify({ path }),
    }),
  safeDelete: (path: string, requireDuplicate = true) =>
    requestJson<OperationRecord>("/api/ops/safe-delete", {
      method: "POST",
      body: JSON.stringify({ path, require_duplicate: requireDuplicate }),
    }),
  safeDeleteBatch: (paths: string[], requireDuplicate = true) =>
    requestJson<SafeDeleteBatchResponse>("/api/ops/safe-delete-batch", {
      method: "POST",
      body: JSON.stringify({ paths, require_duplicate: requireDuplicate }),
    }),
  groups: (
    params: {
      path_filter?: string;
      group_type?: "topic" | "folder_category";
      limit?: number;
    } = {},
    signal?: AbortSignal
  ) => {
    const sp = new URLSearchParams();
    if (params.path_filter) sp.set("path_filter", params.path_filter);
    if (params.group_type) sp.set("group_type", params.group_type);
    if (params.limit != null) sp.set("limit", String(params.limit));
    const qs = sp.toString();
    return requestJson<FileGroupsResponse>(`/api/groups${qs ? `?${qs}` : ""}`, { signal });
  },
  organizeGroup: (destinationFolder: string, paths: string[]) =>
    requestJson<OrganizeGroupResponse>("/api/ops/organize-group", {
      method: "POST",
      body: JSON.stringify({ destination_folder: destinationFolder, paths }),
    }),
};
