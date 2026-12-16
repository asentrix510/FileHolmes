import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { AnalyticsResponse } from "../api/types";
import { formatBytes, formatDate } from "../utils/format";

export function AnalyticsPage() {
  const [data, setData] = useState<AnalyticsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    api
      .analytics(10, controller.signal)
      .then(setData)
      .catch((e: Error) => {
        if (e.name !== "AbortError") setError(e.message);
      });
    return () => controller.abort();
  }, []);

  if (error) return <p className="text-rose-400">{error}</p>;
  if (!data) return <p className="text-slate-400">Loading storage analytics...</p>;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold">Storage Analytics</h2>
        <p className="text-sm text-slate-400">
          Deterministic SQL breakdowns across {data.total_files.toLocaleString()} indexed files (
          {formatBytes(data.total_bytes)}).
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h3 className="mb-3 text-base font-semibold">Largest Files</h3>
          <ul className="space-y-2 text-sm">
            {data.largest_files.map((f) => (
              <li key={f.file_id} className="flex justify-between gap-2 border-b border-slate-800/60 pb-1">
                <span className="truncate text-slate-200" title={f.path}>
                  {f.name}
                </span>
                <span className="shrink-0 text-slate-400">{formatBytes(f.size_bytes)}</span>
              </li>
            ))}
          </ul>
        </section>

        <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h3 className="mb-3 text-base font-semibold">Largest Folders (Direct / Subtree)</h3>
          <ul className="space-y-2 text-sm">
            {data.largest_folders.map((fo) => (
              <li key={fo.folder_id} className="flex justify-between gap-2 border-b border-slate-800/60 pb-1">
                <span className="truncate text-slate-200" title={fo.path}>
                  {fo.name}
                </span>
                <span className="shrink-0 text-slate-400">
                  {formatBytes(fo.direct_bytes)} / {formatBytes(fo.subtree_bytes)}
                </span>
              </li>
            ))}
          </ul>
        </section>

        <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h3 className="mb-3 text-base font-semibold">Top Extensions</h3>
          <ul className="space-y-2 text-sm">
            {data.top_extensions.map((ext) => (
              <li key={ext.extension} className="flex justify-between border-b border-slate-800/60 pb-1">
                <span>
                  {ext.extension} ({ext.file_count})
                </span>
                <span className="text-slate-400">{formatBytes(ext.total_bytes)}</span>
              </li>
            ))}
          </ul>
        </section>

        <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h3 className="mb-3 text-base font-semibold">Oldest Files</h3>
          <ul className="space-y-2 text-sm">
            {data.oldest_files.map((f) => (
              <li key={f.file_id} className="flex justify-between gap-2 border-b border-slate-800/60 pb-1">
                <span className="truncate text-slate-200">{f.name}</span>
                <span className="shrink-0 text-xs text-slate-400">{formatDate(f.modified_at)}</span>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
