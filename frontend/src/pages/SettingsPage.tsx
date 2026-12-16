import { FormEvent, useEffect, useState } from "react";
import { api } from "../api/client";
import type { DriveInfo, ScanJobStatus } from "../api/types";
import { formatBytes } from "../utils/format";

export function SettingsPage() {
  const [drives, setDrives] = useState<DriveInfo[]>([]);
  const [rootInput, setRootInput] = useState("C:\\");
  const [extractDocs, setExtractDocs] = useState(true);
  const [genEmbeddings, setGenEmbeddings] = useState(false);
  const [job, setJob] = useState<ScanJobStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.drives().then(setDrives).catch((e: Error) => setError(e.message));
    api.scanStatus().then(setJob).catch(() => {});
  }, []);

  useEffect(() => {
    if (job?.status !== "running") return;
    const timer = window.setInterval(() => {
      api
        .scanStatus()
        .then(setJob)
        .catch((e: Error) => setError(e.message));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [job?.status]);

  const triggerScan = async (e: FormEvent) => {
    e.preventDefault();
    if (!rootInput.trim()) return;
    setError(null);
    try {
      const started = await api.startScan({
        roots: [rootInput.trim()],
        extract_documents: extractDocs,
        sync_fts: true,
        generate_embeddings: genEmbeddings,
      });
      setJob(started);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const stopRunningScan = async () => {
    try {
      const updated = await api.stopScan();
      setJob(updated);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const isRunning = job?.status === "running";

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold">Settings & Scanner</h2>
        <p className="text-sm text-slate-400">
          Select a drive (e.g. C:\) or folder to index in the background while keeping the UI
          responsive. System and cache folders (Windows, Program Files, AppData, node_modules) are
          skipped automatically.
        </p>
      </div>

      <form
        onSubmit={triggerScan}
        className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/60 p-5"
      >
        <div>
          <label className="mb-1 block text-sm font-medium">Drive or Folder Path to Index</label>
          <input
            value={rootInput}
            onChange={(e) => setRootInput(e.target.value)}
            placeholder="e.g. C:\ or C:\Users\karsn\Documents"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-4 py-2 text-sm text-white"
          />
        </div>
        <div className="flex flex-wrap gap-6 text-sm text-slate-300">
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={extractDocs}
              onChange={(e) => setExtractDocs(e.target.checked)}
            />
            Extract text & chunks (PDF/Office/Code)
          </label>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={genEmbeddings}
              onChange={(e) => setGenEmbeddings(e.target.checked)}
            />
            Generate semantic embeddings (slower on full C:\)
          </label>
        </div>
        <div className="flex gap-3">
          <button
            type="submit"
            disabled={isRunning}
            className="rounded-lg bg-sky-500 px-5 py-2 text-sm font-medium text-slate-950 hover:bg-sky-400 disabled:opacity-50"
          >
            {isRunning ? "Scanning in background..." : "Start Incremental Scan"}
          </button>
          {isRunning && (
            <button
              type="button"
              onClick={stopRunningScan}
              className="rounded-lg border border-rose-500/60 px-4 py-2 text-sm font-medium text-rose-300 hover:bg-rose-950/40"
            >
              Stop Scan
            </button>
          )}
        </div>
      </form>

      {error && <p className="text-sm text-rose-400">{error}</p>}

      {isRunning && job && (
        <div className="rounded-xl border border-sky-500/40 bg-sky-950/30 p-4 text-sm text-sky-200">
          <div className="font-medium capitalize">
            Running ({job.phase.replace("_", " ")}) — {job.roots.join(", ")}
          </div>
          <div className="mt-1 text-xs text-sky-300">
            Folders scanned: {job.folders_scanned.toLocaleString()} · New/updated files indexed:{" "}
            {job.files_indexed.toLocaleString()}
            {job.documents_total > 0 &&
              ` · Documents extracted: ${job.documents_processed.toLocaleString()} / ${job.documents_total.toLocaleString()}`}
            {" · "}Skipped inaccessible: {job.errors_count}
          </div>
        </div>
      )}

      {job?.status === "failed" && job.error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-950/30 p-4 text-sm text-rose-200">
          Scan failed: {job.error}
        </div>
      )}

      {(job?.status === "completed" || job?.status === "cancelled") && job.result && (
        <div className="rounded-xl border border-emerald-500/40 bg-emerald-950/25 p-4 text-sm text-emerald-200">
          Scan {job.status} in {job.result.duration_seconds}s — Added: {job.result.files_added},
          Modified: {job.result.files_modified}, Unchanged (skipped): {job.result.files_unchanged},
          Deleted: {job.result.files_deleted}, Chunks created: {job.result.chunks_created},
          Inaccessible skipped: {job.result.errors_count}.
        </div>
      )}

      <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
        <h3 className="mb-3 text-base font-semibold">Detected Drives (click to select)</h3>
        <div className="grid gap-3 sm:grid-cols-2">
          {drives.map((d) => (
            <button
              key={d.path}
              type="button"
              disabled={!d.is_accessible}
              onClick={() => setRootInput(d.path)}
              className="rounded-lg bg-slate-950/70 p-3 text-left text-sm transition hover:border hover:border-sky-500/50 disabled:opacity-50"
            >
              <div className="flex justify-between font-medium">
                <span>{d.path}</span>
                <span className="text-xs uppercase text-sky-300">{d.drive_type}</span>
              </div>
              <div className="mt-1 text-xs text-slate-400">
                {d.is_accessible
                  ? `${formatBytes(d.free_bytes)} free of ${formatBytes(d.total_bytes)}`
                  : "Not ready / inaccessible"}
              </div>
            </button>
          ))}
        </div>
      </section>
    </div>
  );
}
