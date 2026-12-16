import { FormEvent, useEffect, useState } from "react";
import { api } from "../api/client";
import type { DriveInfo, ScanResponse } from "../api/types";
import { formatBytes } from "../utils/format";

export function SettingsPage() {
  const [drives, setDrives] = useState<DriveInfo[]>([]);
  const [rootInput, setRootInput] = useState("");
  const [extractDocs, setExtractDocs] = useState(true);
  const [genEmbeddings, setGenEmbeddings] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [result, setResult] = useState<ScanResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.drives().then(setDrives).catch((e: Error) => setError(e.message));
  }, []);

  const triggerScan = async (e: FormEvent) => {
    e.preventDefault();
    if (!rootInput.trim()) return;
    setScanning(true);
    setError(null);
    try {
      const res = await api.scan({
        roots: [rootInput.trim()],
        extract_documents: extractDocs,
        sync_fts: true,
        generate_embeddings: genEmbeddings,
      });
      setResult(res);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setScanning(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold">Settings & Scanner</h2>
        <p className="text-sm text-slate-400">
          Select folders to index locally and inspect detected Windows drives.
        </p>
      </div>

      <form
        onSubmit={triggerScan}
        className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/60 p-5"
      >
        <div>
          <label className="mb-1 block text-sm font-medium">Folder Path to Index</label>
          <input
            value={rootInput}
            onChange={(e) => setRootInput(e.target.value)}
            placeholder="e.g. C:\Users\karsn\Documents"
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
            Generate semantic embeddings (Sentence Transformers)
          </label>
        </div>
        <button
          type="submit"
          disabled={scanning}
          className="rounded-lg bg-sky-500 px-5 py-2 text-sm font-medium text-slate-950 hover:bg-sky-400 disabled:opacity-50"
        >
          {scanning ? "Scanning..." : "Start Incremental Scan"}
        </button>
      </form>

      {error && <p className="text-sm text-rose-400">{error}</p>}

      {result && (
        <div className="rounded-xl border border-emerald-500/40 bg-emerald-950/25 p-4 text-sm text-emerald-200">
          Scan finished in {result.duration_seconds}s — Added: {result.files_added}, Modified:{" "}
          {result.files_modified}, Unchanged (skipped): {result.files_unchanged}, Deleted:{" "}
          {result.files_deleted}, Chunks created: {result.chunks_created}.
        </div>
      )}

      <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
        <h3 className="mb-3 text-base font-semibold">Detected Drives</h3>
        <div className="grid gap-3 sm:grid-cols-2">
          {drives.map((d) => (
            <div key={d.path} className="rounded-lg bg-slate-950/70 p-3 text-sm">
              <div className="flex justify-between font-medium">
                <span>{d.path}</span>
                <span className="text-xs uppercase text-sky-300">{d.drive_type}</span>
              </div>
              <div className="mt-1 text-xs text-slate-400">
                {d.is_accessible
                  ? `${formatBytes(d.free_bytes)} free of ${formatBytes(d.total_bytes)}`
                  : "Not ready / inaccessible"}
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
