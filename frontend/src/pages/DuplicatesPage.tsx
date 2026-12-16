import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { DuplicatesResponse } from "../api/types";
import { formatBytes } from "../utils/format";

export function DuplicatesPage() {
  const [data, setData] = useState<DuplicatesResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    api
      .duplicates(false, controller.signal)
      .then(setData)
      .catch((e: Error) => {
        if (e.name !== "AbortError") setError(e.message);
      });
    return () => controller.abort();
  }, []);

  if (error) return <p className="text-rose-400">{error}</p>;
  if (!data) return <p className="text-slate-400">Checking exact SHA-256 duplicates...</p>;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold">Duplicate Finder</h2>
        <p className="text-sm text-slate-400">
          {data.total_groups} duplicate group{data.total_groups === 1 ? "" : "s"} wasting{" "}
          <span className="font-semibold text-amber-300">
            {formatBytes(data.total_wasted_bytes)}
          </span>{" "}
          (advisory only — nothing is auto-deleted).
        </p>
      </div>

      {data.groups.length === 0 ? (
        <p className="text-sm text-slate-400">No exact duplicate files found.</p>
      ) : (
        <div className="space-y-4">
          {data.groups.map((g) => (
            <div key={g.sha256} className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="mb-2 flex flex-wrap justify-between gap-2 text-xs text-slate-400">
                <span>SHA-256: {g.sha256.slice(0, 16)}...</span>
                <span>
                  {formatBytes(g.size_bytes)} each · {formatBytes(g.wasted_bytes)} wasted
                </span>
              </div>
              <ul className="space-y-1 text-sm">
                {g.files.map((f) => (
                  <li key={f.file_id} className="rounded bg-slate-950/70 px-3 py-1.5 text-slate-200">
                    <span className="font-medium">{f.name}</span> —{" "}
                    <span className="text-xs text-slate-400">{f.path}</span>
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
