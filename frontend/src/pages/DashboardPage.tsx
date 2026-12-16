import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { AnalyticsResponse, HealthResponse, ProjectInfo } from "../api/types";
import { formatBytes } from "../utils/format";

export function DashboardPage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [analytics, setAnalytics] = useState<AnalyticsResponse | null>(null);
  const [projects, setProjects] = useState<ProjectInfo[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      api.health(controller.signal),
      api.analytics(5, controller.signal),
      api.projects(controller.signal),
    ])
      .then(([h, a, p]) => {
        setHealth(h);
        setAnalytics(a);
        setProjects(p);
      })
      .catch((err: Error) => {
        if (err.name !== "AbortError") setError(err.message);
      });
    return () => controller.abort();
  }, []);

  if (error) {
    return (
      <div className="rounded-lg border border-rose-500/40 bg-rose-950/30 p-4 text-rose-200">
        Failed to reach FileHolmes API: {error}. Start FastAPI on port 8000.
      </div>
    );
  }

  if (!health || !analytics) {
    return <p className="text-slate-400">Loading dashboard...</p>;
  }

  const maxCatBytes = Math.max(1, ...analytics.by_category.map((c) => c.total_bytes));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-semibold">Dashboard</h2>
          <p className="text-sm text-slate-400">
            Local-first filesystem index ({health.app_name} v{health.version})
          </p>
        </div>
        <Link
          to="/settings"
          className="rounded-lg bg-sky-500 px-4 py-2 text-sm font-medium text-slate-950 hover:bg-sky-400"
        >
          Scan Folder
        </Link>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Indexed Files" value={analytics.total_files.toLocaleString()} />
        <StatCard label="Indexed Folders" value={analytics.total_folders.toLocaleString()} />
        <StatCard label="Total Storage" value={formatBytes(analytics.total_bytes)} />
        <StatCard
          label="Duplicate Waste"
          value={formatBytes(analytics.cached_duplicate_wasted_bytes)}
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <h3 className="mb-4 text-base font-semibold">Storage by Category</h3>
          {analytics.by_category.length === 0 ? (
            <p className="text-sm text-slate-400">No files indexed yet. Run a scan in Settings.</p>
          ) : (
            <div className="space-y-3">
              {analytics.by_category.map((cat) => (
                <div key={cat.category}>
                  <div className="mb-1 flex justify-between text-xs">
                    <span className="capitalize text-slate-200">
                      {cat.category} ({cat.file_count})
                    </span>
                    <span className="text-slate-400">{formatBytes(cat.total_bytes)}</span>
                  </div>
                  <div className="h-2 rounded-full bg-slate-800">
                    <div
                      className="h-2 rounded-full bg-sky-500"
                      style={{
                        width: `${Math.max(3, Math.round((cat.total_bytes / maxCatBytes) * 100))}%`,
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <h3 className="mb-4 text-base font-semibold">Detected Dev Projects ({projects.length})</h3>
          {projects.length === 0 ? (
            <p className="text-sm text-slate-400">No projects detected yet.</p>
          ) : (
            <ul className="space-y-2 text-sm">
              {projects.slice(0, 6).map((p) => (
                <li
                  key={p.root_path}
                  className="flex items-center justify-between rounded-lg bg-slate-950/60 px-3 py-2"
                >
                  <div>
                    <div className="font-medium text-slate-100">{p.name}</div>
                    <div className="text-xs text-slate-400">{p.root_path}</div>
                  </div>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-xs text-sky-300">
                    {p.project_type}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}

function StatCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
      <div className="text-xs uppercase tracking-wide text-slate-400">{label}</div>
      <div className="mt-1 text-2xl font-semibold text-white">{value}</div>
    </div>
  );
}
