import { FormEvent, useState } from "react";
import { api } from "../api/client";
import { SafeDeleteButton } from "../components/SafeDeleteButton";
import type { SearchHit } from "../api/types";
import { formatBytes } from "../utils/format";

export function SearchPage() {
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<"hybrid" | "keyword" | "semantic">("hybrid");
  const [category, setCategory] = useState("");
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [total, setTotal] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runSearch = async (e: FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await api.search({
        q: query,
        mode,
        category: category || undefined,
        limit: 25,
      });
      setHits(res.hits);
      setTotal(res.total_count);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold">Smart Search</h2>
        <p className="text-sm text-slate-400">
          Combine SQLite FTS5 keywords and Sentence Transformer semantic retrieval.
        </p>
      </div>

      <form onSubmit={runSearch} className="flex flex-wrap gap-3">
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search filenames or concepts (e.g. CPU scheduling notes)..."
          className="min-w-[260px] flex-1 rounded-lg border border-slate-700 bg-slate-900 px-4 py-2 text-sm text-white"
        />
        <select
          value={mode}
          onChange={(e) => setMode(e.target.value as "hybrid" | "keyword" | "semantic")}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
        >
          <option value="hybrid">Hybrid (RRF)</option>
          <option value="keyword">Keyword (FTS5)</option>
          <option value="semantic">Semantic (Vectors)</option>
        </select>
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
        >
          <option value="">Any Category</option>
          <option value="document">Document</option>
          <option value="code">Code</option>
          <option value="image">Image</option>
        </select>
        <button
          type="submit"
          disabled={loading}
          className="rounded-lg bg-sky-500 px-5 py-2 text-sm font-medium text-slate-950 hover:bg-sky-400 disabled:opacity-50"
        >
          {loading ? "Searching..." : "Search"}
        </button>
      </form>

      {error && <p className="text-sm text-rose-400">{error}</p>}

      {total !== null && (
        <p className="text-xs text-slate-400">
          Found {total} matching file{total === 1 ? "" : "s"}
        </p>
      )}

      <div className="space-y-3">
        {hits.map((h) => (
          <div
            key={h.file_id}
            className="rounded-xl border border-slate-800 bg-slate-900/60 p-4"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-medium text-sky-300">{h.name}</div>
              <div className="flex flex-wrap items-center gap-2 text-xs text-slate-400">
                <span className="rounded bg-slate-800 px-2 py-0.5">{h.category}</span>
                <span className="rounded bg-slate-800 px-2 py-0.5">{h.matched_in}</span>
                <span>{formatBytes(h.size_bytes)}</span>
                <SafeDeleteButton
                  path={h.path}
                  requireDuplicate={false}
                  onDeleted={(deletedPath) => {
                    setHits((prev) => prev.filter((item) => item.path !== deletedPath));
                    setTotal((prev) => (prev === null ? null : Math.max(0, prev - 1)));
                  }}
                  onError={(msg) => setError(msg)}
                />
              </div>
            </div>
            <div className="mt-1 break-all text-xs text-slate-400">{h.path}</div>
            {h.snippet && (
              <p className="mt-2 rounded bg-slate-950/70 p-2 text-sm text-slate-200">{h.snippet}</p>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
