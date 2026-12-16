import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import { SafeDeleteButton } from "../components/SafeDeleteButton";
import type { DuplicatesResponse } from "../api/types";
import { formatBytes } from "../utils/format";

export function DuplicatesPage() {
  const [data, setData] = useState<DuplicatesResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [filterText, setFilterText] = useState("");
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

  const handleSafeDeleted = (deletedPath: string) => {
    setNotice(`Moved to Recycle Bin: ${deletedPath}`);
    setData((prev) => {
      if (!prev) return prev;
      const updatedGroups = prev.groups
        .map((g) => {
          const remaining = g.files.filter((f) => f.path !== deletedPath);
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

  if (error) return <p className="text-rose-400">{error}</p>;
  if (!data) return <p className="text-slate-400">Checking exact SHA-256 duplicates...</p>;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold">Duplicate Finder</h2>
          <p className="text-sm text-slate-400">
            {data.total_groups} duplicate group{data.total_groups === 1 ? "" : "s"} wasting{" "}
            <span className="font-semibold text-amber-300">
              {formatBytes(data.total_wasted_bytes)}
            </span>{" "}
            (manual review — open the folder to delete any copy yourself).
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadDuplicates()}
          disabled={refreshing}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800 disabled:opacity-50"
        >
          {refreshing ? "Refreshing..." : "Refresh List"}
        </button>
      </div>

      {data.groups.length > 0 && (
        <input
          value={filterText}
          onChange={(e) => setFilterText(e.target.value)}
          placeholder="Filter duplicate groups by file name or folder path..."
          className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500"
        />
      )}

      {notice && (
        <p className="rounded-lg border border-amber-500/30 bg-amber-950/30 px-3 py-2 text-xs text-amber-200">
          {notice}
        </p>
      )}

      {filteredGroups.length === 0 ? (
        <p className="text-sm text-slate-400">
          {data.groups.length === 0
            ? "No exact duplicate files found."
            : "No duplicate groups match your filter."}
        </p>
      ) : (
        <div className="space-y-4">
          {filteredGroups.map((g) => (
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
                {g.files.map((f) => (
                  <li
                    key={f.file_id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded bg-slate-950/70 px-3 py-2 text-slate-200"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium">{f.name}</span>
                        <span className="text-xs text-slate-500">
                          {new Date(f.modified_at).toLocaleDateString()}
                        </span>
                      </div>
                      <div className="break-all text-xs text-slate-400">{f.path}</div>
                    </div>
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
                        onDeleted={handleSafeDeleted}
                        onError={(msg) => setNotice(msg)}
                      />
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
