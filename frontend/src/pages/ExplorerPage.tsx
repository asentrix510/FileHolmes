import { useEffect, useState } from "react";
import { ChevronRight, Folder } from "lucide-react";
import { api } from "../api/client";
import { SafeDeleteButton } from "../components/SafeDeleteButton";
import type { FileDetail, FileItem, FolderItem } from "../api/types";
import { formatBytes, formatDate } from "../utils/format";

export function ExplorerPage() {
  const [folders, setFolders] = useState<FolderItem[]>([]);
  const [breadcrumbs, setBreadcrumbs] = useState<FolderItem[]>([]);
  const [files, setFiles] = useState<FileItem[]>([]);
  const [totalFiles, setTotalFiles] = useState(0);
  const [category, setCategory] = useState("");
  const [selected, setSelected] = useState<FileDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  const activeFolder = breadcrumbs[breadcrumbs.length - 1] ?? null;

  useEffect(() => {
    api
      .folders(activeFolder?.id ?? null)
      .then(setFolders)
      .catch((e: Error) => setError(e.message));
  }, [activeFolder?.id]);

  useEffect(() => {
    api
      .files({
        folder_id: activeFolder?.id,
        category: category || undefined,
        limit: 50,
        offset: 0,
      })
      .then((res) => {
        setFiles(res.items);
        setTotalFiles(res.total_count);
      })
      .catch((e: Error) => setError(e.message));
  }, [activeFolder?.id, category]);

  const openFile = (id: number) => {
    api
      .fileDetail(id)
      .then(setSelected)
      .catch((e: Error) => setError(e.message));
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-2xl font-semibold">File Explorer</h2>
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm"
        >
          <option value="">All Categories</option>
          <option value="document">Documents</option>
          <option value="code">Code</option>
          <option value="image">Images</option>
          <option value="video">Videos</option>
          <option value="archive">Archives</option>
          <option value="other">Other</option>
        </select>
      </div>

      <div className="flex flex-wrap items-center gap-1 text-sm text-slate-300">
        <button
          onClick={() => setBreadcrumbs([])}
          className="rounded px-2 py-1 hover:bg-slate-800"
        >
          Roots
        </button>
        {breadcrumbs.map((crumb, idx) => (
          <span key={crumb.id} className="flex items-center gap-1">
            <ChevronRight className="h-4 w-4 text-slate-500" />
            <button
              onClick={() => setBreadcrumbs(breadcrumbs.slice(0, idx + 1))}
              className="rounded px-2 py-1 hover:bg-slate-800"
            >
              {crumb.name}
            </button>
          </span>
        ))}
      </div>

      {error && <p className="text-sm text-rose-400">{error}</p>}

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          {folders.length > 0 && (
            <div className="grid gap-2 sm:grid-cols-2">
              {folders.map((fo) => (
                <button
                  key={fo.id}
                  onClick={() => setBreadcrumbs([...breadcrumbs, fo])}
                  className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-900/60 px-3 py-2 text-left hover:border-sky-500/50"
                >
                  <span className="flex items-center gap-2 truncate text-sm font-medium">
                    <Folder className="h-4 w-4 shrink-0 text-sky-400" />
                    <span className="truncate">{fo.name}</span>
                  </span>
                  <span className="text-xs text-slate-400">{fo.direct_file_count} files</span>
                </button>
              ))}
            </div>
          )}

          <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900/60">
            <div className="border-b border-slate-800 px-4 py-2 text-xs text-slate-400">
              Showing {files.length} of {totalFiles} files
            </div>
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs text-slate-400">
                <tr>
                  <th className="px-4 py-2">Name</th>
                  <th className="px-4 py-2">Category</th>
                  <th className="px-4 py-2">Size</th>
                </tr>
              </thead>
              <tbody>
                {files.map((f) => (
                  <tr
                    key={f.id}
                    onClick={() => openFile(f.id)}
                    className="cursor-pointer border-b border-slate-800/60 hover:bg-slate-800/50"
                  >
                    <td className="px-4 py-2 font-medium text-slate-100">{f.name}</td>
                    <td className="px-4 py-2 capitalize text-slate-300">{f.category}</td>
                    <td className="px-4 py-2 text-slate-400">{formatBytes(f.size_bytes)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <aside className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h3 className="mb-3 text-base font-semibold">File Details</h3>
          {!selected ? (
            <p className="text-sm text-slate-400">Select a file to inspect metadata and text.</p>
          ) : (
            <div className="space-y-2 text-xs">
              <div className="text-sm font-semibold text-white">{selected.name}</div>
              <div className="break-all text-slate-400">{selected.path}</div>
              <div>Category: {selected.category}</div>
              <div>Size: {formatBytes(selected.size_bytes)}</div>
              <div>Modified: {formatDate(selected.modified_at)}</div>
              <div>Extraction: {selected.extraction_status ?? "not run"}</div>
              <div>Chunks: {selected.chunk_count}</div>
              <div className="pt-2">
                <SafeDeleteButton
                  path={selected.path}
                  requireDuplicate={false}
                  onDeleted={(deletedPath) => {
                    setFiles((prev) => prev.filter((item) => item.path !== deletedPath));
                    setTotalFiles((prev) => Math.max(0, prev - 1));
                    setSelected(null);
                    setError(null);
                  }}
                  onError={(msg) => setError(msg)}
                />
              </div>
              {selected.text_preview && (
                <pre className="mt-3 max-h-60 overflow-auto whitespace-pre-wrap rounded bg-slate-950 p-2 text-slate-300">
                  {selected.text_preview}
                </pre>
              )}
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
