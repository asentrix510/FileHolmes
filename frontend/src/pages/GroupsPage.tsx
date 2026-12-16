import { FormEvent, useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { FileGroup, FileGroupsResponse } from "../api/types";
import { formatBytes } from "../utils/format";

export function GroupsPage() {
  const [data, setData] = useState<FileGroupsResponse | null>(null);
  const [groupType, setGroupType] = useState<"" | "topic" | "folder_category">("");
  const [pathInput, setPathInput] = useState("");
  const [appliedFilter, setAppliedFilter] = useState("");
  const [destByGroup, setDestByGroup] = useState<Record<string, string>>({});
  const [selectedByGroup, setSelectedByGroup] = useState<Record<string, Set<string>>>({});
  const [previewGroupId, setPreviewGroupId] = useState<string | null>(null);
  const [busyGroupId, setBusyGroupId] = useState<string | null>(null);
  const [lastUndoIds, setLastUndoIds] = useState<number[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadGroups = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      try {
        const res = await api.groups(
          {
            path_filter: appliedFilter || undefined,
            group_type: groupType || undefined,
            limit: 60,
          },
          signal
        );
        setData(res);
        setDestByGroup((prev) => {
          const next = { ...prev };
          for (const g of res.groups) {
            if (!(g.group_id in next)) next[g.group_id] = g.suggested_folder;
          }
          return next;
        });
        setSelectedByGroup(() => {
          const next: Record<string, Set<string>> = {};
          for (const g of res.groups) {
            next[g.group_id] = new Set(g.files.map((f) => f.path));
          }
          return next;
        });
        setError(null);
      } catch (e) {
        const err = e as Error;
        if (err.name !== "AbortError") setError(err.message);
      } finally {
        setLoading(false);
      }
    },
    [appliedFilter, groupType]
  );

  useEffect(() => {
    const controller = new AbortController();
    void loadGroups(controller.signal);
    return () => controller.abort();
  }, [loadGroups]);

  const applyFilter = (e: FormEvent) => {
    e.preventDefault();
    setAppliedFilter(pathInput.trim());
  };

  const toggleFile = (groupId: string, path: string) => {
    setSelectedByGroup((prev) => {
      const current = new Set(prev[groupId] ?? []);
      if (current.has(path)) current.delete(path);
      else current.add(path);
      return { ...prev, [groupId]: current };
    });
  };

  const organizeGroup = async (group: FileGroup) => {
    const dest = (destByGroup[group.group_id] ?? group.suggested_folder).trim();
    const paths = Array.from(selectedByGroup[group.group_id] ?? []);
    if (!dest || paths.length === 0) return;

    setBusyGroupId(group.group_id);
    setNotice(null);
    setError(null);
    try {
      const res = await api.organizeGroup(dest, paths);
      setLastUndoIds(res.operation_ids);
      setPreviewGroupId(null);
      const skippedText =
        res.skipped.length > 0 ? ` (${res.skipped.length} skipped due to collision/guard)` : "";
      setNotice(
        `Moved ${res.moved_paths.length} file${res.moved_paths.length === 1 ? "" : "s"} into ${res.destination_folder}${skippedText}.`
      );
      await loadGroups();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusyGroupId(null);
    }
  };

  const undoLastGroupMove = async () => {
    if (lastUndoIds.length === 0) return;
    setError(null);
    try {
      // Undo in reverse order (moves before mkdir).
      for (const opId of [...lastUndoIds].reverse()) {
        await api.undoOp(opId);
      }
      setLastUndoIds([]);
      setNotice("Undid last group organization move cleanly.");
      await loadGroups();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold">Smart File Grouping</h2>
          <p className="text-sm text-slate-400">
            Clusters related files by shared topic and organizes cluttered folders into clean subfolders (previewed & undoable).
          </p>
        </div>
        {data && (
          <div className="text-xs text-slate-400">
            {data.total_groups} groups · {data.total_files_grouped} files ({formatBytes(data.total_bytes_grouped)})
          </div>
        )}
      </div>

      <form onSubmit={applyFilter} className="flex flex-wrap items-center gap-3">
        <div className="inline-flex rounded-lg border border-slate-800 bg-slate-900 p-1 text-xs">
          {(
            [
              ["", "All Groups"],
              ["topic", "Topic Clusters"],
              ["folder_category", "Messy Folders"],
            ] as const
          ).map(([val, label]) => (
            <button
              key={label}
              type="button"
              onClick={() => setGroupType(val)}
              className={`rounded-md px-3 py-1.5 font-medium transition-colors ${
                groupType === val
                  ? "bg-sky-500/20 text-sky-300"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <input
          value={pathInput}
          onChange={(e) => setPathInput(e.target.value)}
          placeholder="Focus on a folder or keyword (e.g. Downloads, OneDrive, Resume)..."
          className="min-w-[240px] flex-1 rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500"
        />
        <button
          type="submit"
          className="rounded-lg bg-sky-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400"
        >
          Group Files
        </button>
      </form>

      {error && <p className="text-sm text-rose-400">{error}</p>}

      {notice && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-500/30 bg-emerald-950/30 px-4 py-2.5 text-xs text-emerald-200">
          <span>{notice}</span>
          {lastUndoIds.length > 0 && (
            <button
              type="button"
              onClick={() => void undoLastGroupMove()}
              className="rounded border border-emerald-400/50 bg-emerald-500/20 px-3 py-1 font-semibold text-emerald-100 hover:bg-emerald-500/30"
            >
              Undo Last Move
            </button>
          )}
        </div>
      )}

      {loading ? (
        <p className="text-sm text-slate-400">Analyzing file topics and folder clutter...</p>
      ) : !data || data.groups.length === 0 ? (
        <p className="text-sm text-slate-400">
          No file groups matched that filter. Try clearing the filter or scanning personal folders like Documents/Downloads.
        </p>
      ) : (
        <div className="space-y-4">
          {data.groups.map((g) => {
            const selected = selectedByGroup[g.group_id] ?? new Set<string>();
            const dest = destByGroup[g.group_id] ?? g.suggested_folder;
            const isPreviewOpen = previewGroupId === g.group_id;
            const isBusy = busyGroupId === g.group_id;

            return (
              <div key={g.group_id} className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 space-y-3">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-base font-semibold text-white">{g.title}</h3>
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                          g.group_type === "topic"
                            ? "bg-violet-500/15 text-violet-300"
                            : "bg-sky-500/15 text-sky-300"
                        }`}
                      >
                        {g.group_type === "topic" ? "Topic Cluster" : "Messy Folder"}
                      </span>
                      <span className="text-xs text-slate-400">
                        {g.file_count} files · {formatBytes(g.total_bytes)}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-slate-400">{g.reason}</p>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
                  <span className="text-xs text-slate-400">Target folder:</span>
                  <input
                    value={dest}
                    onChange={(e) =>
                      setDestByGroup((prev) => ({ ...prev, [g.group_id]: e.target.value }))
                    }
                    className="min-w-[240px] flex-1 rounded border border-slate-800 bg-slate-900 px-2.5 py-1 text-xs text-slate-100"
                  />
                  <button
                    type="button"
                    onClick={() =>
                      setPreviewGroupId((cur) => (cur === g.group_id ? null : g.group_id))
                    }
                    className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-800"
                  >
                    {isPreviewOpen ? "Hide Plan" : "Preview Plan"}
                  </button>
                  <button
                    type="button"
                    disabled={isBusy || selected.size === 0}
                    onClick={() => void organizeGroup(g)}
                    className="rounded bg-emerald-600 px-3 py-1 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
                  >
                    {isBusy
                      ? "Moving..."
                      : `Move ${selected.size} File${selected.size === 1 ? "" : "s"} (Undoable)`}
                  </button>
                </div>

                {isPreviewOpen && (
                  <div className="rounded-lg border border-sky-500/30 bg-sky-950/20 px-3 py-2 text-xs text-sky-200">
                    Dry-run plan: Will ensure <strong>{dest}</strong> exists and safely move{" "}
                    <strong>{selected.size}</strong> file{selected.size === 1 ? "" : "s"} into it
                    without overwriting existing files. Every move is recorded in Operation History and can be undone.
                  </div>
                )}

                <ul className="max-h-56 space-y-1 overflow-y-auto pr-1 text-xs">
                  {g.files.map((f) => (
                    <li
                      key={f.file_id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded bg-slate-950/60 px-2.5 py-1.5 text-slate-200"
                    >
                      <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-2">
                        <input
                          type="checkbox"
                          checked={selected.has(f.path)}
                          onChange={() => toggleFile(g.group_id, f.path)}
                          className="h-3.5 w-3.5 accent-sky-500"
                        />
                        <span className="truncate font-medium">{f.name}</span>
                        <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">
                          {f.category}
                        </span>
                        <span className="text-slate-500">{formatBytes(f.size_bytes)}</span>
                      </label>
                      <div className="flex items-center gap-2">
                        <span className="max-w-xs truncate text-slate-400" title={f.path}>
                          {f.path}
                        </span>
                        <button
                          type="button"
                          onClick={() => void api.revealPath(f.path)}
                          className="rounded border border-sky-500/30 bg-sky-500/10 px-2 py-0.5 text-[11px] text-sky-300 hover:bg-sky-500/20"
                        >
                          Open
                        </button>
                      </div>
                    </li>
                  ))}
                </ul>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
