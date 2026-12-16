import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import { SafeDeleteButton } from "../components/SafeDeleteButton";
import type { DuplicateGroup, DuplicatesResponse } from "../api/types";
import { formatBytes } from "../utils/format";

type DuplicateFile = DuplicateGroup["files"][number];

const PROTECTED_SEGMENTS = new Set([
  ".git",
  ".venv",
  "venv",
  "node_modules",
  "site-packages",
  "__pycache__",
  ".dart_tool",
]);

function isProtectedPath(path: string): boolean {
  return path
    .split(/[\\/]+/)
    .some((part) => PROTECTED_SEGMENTS.has(part.toLowerCase()));
}

function keepPriorityScore(file: DuplicateFile): number {
  const lower = file.path.toLowerCase();
  const nameLower = file.name.toLowerCase();
  let score = 0;
  if (lower.includes("antigravity-backup") || lower.includes("\\backup\\")) score += 40;
  if (lower.includes("\\downloads\\")) score += 20;
  if (/\(\d+\)\.[^.]+$/.test(nameLower) || nameLower.includes("copy of ")) score += 15;
  if (isProtectedPath(file.path)) score -= 100; // Prefer keeping protected/repo copy untouched
  return score;
}

function pickKeepFileId(files: DuplicateFile[]): number {
  const sorted = [...files].sort((a, b) => {
    const scoreDiff = keepPriorityScore(a) - keepPriorityScore(b);
    if (scoreDiff !== 0) return scoreDiff;
    const timeDiff = Date.parse(b.modified_at) - Date.parse(a.modified_at);
    if (!Number.isNaN(timeDiff) && timeDiff !== 0) return timeDiff;
    return a.path.length - b.path.length;
  });
  return sorted[0].file_id;
}

function defaultDeletablePathsForPage(groups: DuplicateGroup[]): Set<string> {
  const selected = new Set<string>();
  for (const g of groups) {
    const keepId = pickKeepFileId(g.files);
    for (const f of g.files) {
      if (f.file_id !== keepId && !isProtectedPath(f.path)) {
        selected.add(f.path);
      }
    }
  }
  return selected;
}

export function DuplicatesPage() {
  const [data, setData] = useState<DuplicatesResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [filterText, setFilterText] = useState("");
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(25);
  const [selectedPaths, setSelectedPaths] = useState<Set<string>>(new Set());
  const [confirmBatch, setConfirmBatch] = useState(false);
  const [batchBusy, setBatchBusy] = useState(false);
  const [copiedId, setCopiedId] = useState<number | null>(null);
  const [openingId, setOpeningId] = useState<number | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const loadDuplicates = useCallback(async (signal?: AbortSignal) => {
    setRefreshing(true);
    try {
      const res = await api.duplicates(false, signal);
      setData(res);
      setError(null);
    } catch (e) {
      const err = e as Error;
      if (err.name !== "AbortError") setError(err.message);
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadDuplicates(controller.signal);
    return () => controller.abort();
  }, [loadDuplicates]);

  const filteredGroups = useMemo(() => {
    if (!data) return [];
    const q = filterText.trim().toLowerCase();
    if (!q) return data.groups;
    return data.groups.filter((g) =>
      g.files.some(
        (f) => f.name.toLowerCase().includes(q) || f.path.toLowerCase().includes(q)
      )
    );
  }, [data, filterText]);

  const totalPages = Math.max(1, Math.ceil(filteredGroups.length / pageSize));
  const safePage = Math.min(page, totalPages - 1);
  const pageGroups = useMemo(
    () => filteredGroups.slice(safePage * pageSize, (safePage + 1) * pageSize),
    [filteredGroups, safePage, pageSize]
  );

  const keepIdByGroup = useMemo(() => {
    const map = new Map<string, number>();
    for (const g of pageGroups) {
      map.set(g.sha256, pickKeepFileId(g.files));
    }
    return map;
  }, [pageGroups]);

  useEffect(() => {
    setSelectedPaths(defaultDeletablePathsForPage(pageGroups));
    setConfirmBatch(false);
  }, [pageGroups]);

  const selectedBytesOnPage = useMemo(() => {
    let total = 0;
    for (const g of pageGroups) {
      for (const f of g.files) {
        if (selectedPaths.has(f.path)) total += g.size_bytes;
      }
    }
    return total;
  }, [pageGroups, selectedPaths]);

  const removeDeletedPathsFromState = (deletedList: string[]) => {
    const deletedSet = new Set(deletedList);
    setData((prev) => {
      if (!prev) return prev;
      const updatedGroups = prev.groups
        .map((g) => {
          const remaining = g.files.filter((f) => !deletedSet.has(f.path));
          if (remaining.length < 2) return null;
          return {
            ...g,
            files: remaining,
            wasted_bytes: g.size_bytes * (remaining.length - 1),
          };
        })
        .filter((g): g is NonNullable<typeof g> => g !== null);
      return {
        groups: updatedGroups,
        total_groups: updatedGroups.length,
        total_wasted_bytes: updatedGroups.reduce((sum, g) => sum + g.wasted_bytes, 0),
      };
    });
  };

  const toggleFileSelection = (group: DuplicateGroup, path: string) => {
    setSelectedPaths((prev) => {
      const next = new Set(prev);
      if (next.has(path)) {
        next.delete(path);
        return next;
      }
      // Always keep at least one unchecked copy in this group.
      const remainingUnchecked = group.files.filter(
        (f) => f.path !== path && !next.has(f.path)
      ).length;
      if (remainingUnchecked < 1) {
        setNotice("At least 1 copy in each duplicate group must remain unchecked.");
        return prev;
      }
      next.add(path);
      return next;
    });
  };

  const handleBatchSafeDelete = async () => {
    const paths = Array.from(selectedPaths);
    if (paths.length === 0) return;
    setBatchBusy(true);
    setNotice(null);
    try {
      const res = await api.safeDeleteBatch(paths, true);
      if (res.deleted_paths.length > 0) {
        removeDeletedPathsFromState(res.deleted_paths);
      }
      const skippedPart =
        res.skipped.length > 0 ? ` · ${res.skipped.length} skipped (protected or last copy)` : "";
      setNotice(
        `Moved ${res.deleted_paths.length} duplicate file${res.deleted_paths.length === 1 ? "" : "s"} to Recycle Bin${skippedPart}.`
      );
      setConfirmBatch(false);
    } catch (e) {
      setNotice((e as Error).message);
    } finally {
      setBatchBusy(false);
    }
  };

  const handleOpenLocation = async (fileId: number, path: string) => {
    setOpeningId(fileId);
    setNotice(null);
    try {
      const res = await api.revealPath(path);
      if (res.missing) {
        setNotice(`Already removed from disk (${path}). Refreshing duplicate groups...`);
        await loadDuplicates();
      }
    } catch (e) {
      setNotice((e as Error).message);
    } finally {
      setOpeningId(null);
    }
  };

  const handleCopyPath = async (fileId: number, path: string) => {
    try {
      await navigator.clipboard.writeText(path);
      setCopiedId(fileId);
      setTimeout(() => setCopiedId((cur) => (cur === fileId ? null : cur)), 1500);
    } catch {
      setNotice(`Copy failed — path: ${path}`);
    }
  };

  if (error) return <p className="text-rose-400">{error}</p>;
  if (!data) return <p className="text-slate-400">Checking exact SHA-256 duplicates...</p>;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold">Duplicate Finder</h2>
          <p className="text-sm text-slate-400">
            {data.total_groups} duplicate group{data.total_groups === 1 ? "" : "s"} wasting{" "}
            <span className="font-semibold text-amber-300">
              {formatBytes(data.total_wasted_bytes)}
            </span>{" "}
            — Safe Delete moves selected duplicates to your Recycle Bin while keeping 1 copy per group.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {selectedPaths.size > 0 && !confirmBatch && (
            <button
              type="button"
              onClick={() => setConfirmBatch(true)}
              className="rounded-lg border border-rose-500/50 bg-rose-500/20 px-3.5 py-1.5 text-xs font-semibold text-rose-200 hover:bg-rose-500/30"
            >
              Safe Delete Page ({selectedPaths.size} files · {formatBytes(selectedBytesOnPage)})
            </button>
          )}
          <button
            type="button"
            onClick={() => void loadDuplicates()}
            disabled={refreshing || batchBusy}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800 disabled:opacity-50"
          >
            {refreshing ? "Refreshing..." : "Refresh List"}
          </button>
        </div>
      </div>

      {confirmBatch && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-500/40 bg-rose-950/30 px-4 py-3 text-xs text-rose-100">
          <span>
            Move <strong>{selectedPaths.size}</strong> selected duplicate files (
            <strong>{formatBytes(selectedBytesOnPage)}</strong>) on this page to the Recycle Bin?
            At least 1 copy of every group will stay on disk.
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => void handleBatchSafeDelete()}
              disabled={batchBusy}
              className="rounded-lg bg-rose-500 px-3 py-1.5 font-semibold text-white hover:bg-rose-400 disabled:opacity-50"
            >
              {batchBusy ? "Moving to Recycle Bin..." : "Confirm Move to Recycle Bin"}
            </button>
            <button
              type="button"
              onClick={() => setConfirmBatch(false)}
              disabled={batchBusy}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-slate-300 hover:bg-slate-800"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {data.groups.length > 0 && (
        <div className="flex flex-wrap items-center gap-3">
          <input
            value={filterText}
            onChange={(e) => {
              setFilterText(e.target.value);
              setPage(0);
            }}
            placeholder="Filter duplicate groups by file name or folder path (e.g. Downloads, (1), .mp4)..."
            className="min-w-[260px] flex-1 rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500"
          />
          <select
            value={pageSize}
            onChange={(e) => {
              setPageSize(Number(e.target.value));
              setPage(0);
            }}
            className="rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-slate-200"
          >
            <option value={25}>25 groups / page</option>
            <option value={50}>50 groups / page</option>
            <option value={100}>100 groups / page</option>
          </select>
        </div>
      )}

      {notice && (
        <p className="rounded-lg border border-amber-500/30 bg-amber-950/30 px-3 py-2 text-xs text-amber-200">
          {notice}
        </p>
      )}

      {pageGroups.length === 0 ? (
        <p className="text-sm text-slate-400">
          {data.groups.length === 0
            ? "No exact duplicate files found."
            : "No duplicate groups match your filter."}
        </p>
      ) : (
        <div className="space-y-4">
          {pageGroups.map((g) => {
            const keepId = keepIdByGroup.get(g.sha256);
            return (
              <div key={g.sha256} className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                <div className="mb-2 flex flex-wrap justify-between gap-2 text-xs text-slate-400">
                  <span>
                    {g.files.length} copies · SHA-256: {g.sha256.slice(0, 16)}...
                  </span>
                  <span>
                    {formatBytes(g.size_bytes)} each · {formatBytes(g.wasted_bytes)} wasted
                  </span>
                </div>
                <ul className="space-y-1.5 text-sm">
                  {g.files.map((f) => {
                    const isKeep = f.file_id === keepId;
                    const isProtected = isProtectedPath(f.path);
                    const isChecked = selectedPaths.has(f.path);
                    return (
                      <li
                        key={f.file_id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded bg-slate-950/70 px-3 py-2 text-slate-200"
                      >
                        <label className="flex min-w-0 flex-1 cursor-pointer items-start gap-2.5">
                          <input
                            type="checkbox"
                            checked={isChecked}
                            disabled={isProtected}
                            onChange={() => toggleFileSelection(g, f.path)}
                            className="mt-1 h-4 w-4 rounded border-slate-600 bg-slate-900 accent-rose-500 disabled:opacity-40"
                          />
                          <div className="min-w-0 flex-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-medium">{f.name}</span>
                              {isKeep && (
                                <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-300">
                                  Suggested Keep
                                </span>
                              )}
                              {isProtected && (
                                <span className="rounded bg-slate-700/60 px-1.5 py-0.5 text-[10px] text-slate-300">
                                  Protected Dir
                                </span>
                              )}
                              <span className="text-xs text-slate-500">
                                {new Date(f.modified_at).toLocaleDateString()}
                              </span>
                            </div>
                            <div className="break-all text-xs text-slate-400">{f.path}</div>
                          </div>
                        </label>
                        <div className="flex shrink-0 items-center gap-2">
                          <button
                            type="button"
                            onClick={() => void handleOpenLocation(f.file_id, f.path)}
                            disabled={openingId === f.file_id}
                            className="rounded border border-sky-500/40 bg-sky-500/15 px-2.5 py-1 text-xs font-medium text-sky-300 hover:bg-sky-500/25 disabled:opacity-50"
                          >
                            {openingId === f.file_id ? "Opening..." : "Open Folder"}
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleCopyPath(f.file_id, f.path)}
                            className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-slate-300 hover:bg-slate-800"
                          >
                            {copiedId === f.file_id ? "Copied" : "Copy Path"}
                          </button>
                          <SafeDeleteButton
                            path={f.path}
                            requireDuplicate={true}
                            onDeleted={(deletedPath) => {
                              setNotice(`Moved to Recycle Bin: ${deletedPath}`);
                              removeDeletedPathsFromState([deletedPath]);
                            }}
                            onError={(msg) => setNotice(msg)}
                          />
                        </div>
                      </li>
                    );
                  })}
                </ul>
              </div>
            );
          })}

          {totalPages > 1 && (
            <div className="flex items-center justify-between border-t border-slate-800 pt-3 text-xs text-slate-400">
              <span>
                Page {safePage + 1} of {totalPages} ({filteredGroups.length} matching groups)
              </span>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={safePage === 0}
                  onClick={() => setPage((p) => Math.max(0, p - 1))}
                  className="rounded border border-slate-700 bg-slate-900 px-3 py-1 text-slate-200 hover:bg-slate-800 disabled:opacity-40"
                >
                  Previous
                </button>
                <button
                  type="button"
                  disabled={safePage >= totalPages - 1}
                  onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))}
                  className="rounded border border-slate-700 bg-slate-900 px-3 py-1 text-slate-200 hover:bg-slate-800 disabled:opacity-40"
                >
                  Next
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
