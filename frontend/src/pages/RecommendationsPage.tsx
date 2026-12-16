import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { OperationPreview, OperationRecord, Recommendation } from "../api/types";

export function RecommendationsPage() {
  const [recs, setRecs] = useState<Recommendation[]>([]);
  const [history, setHistory] = useState<OperationRecord[]>([]);
  const [opType, setOpType] = useState<"move" | "rename" | "mkdir">("move");
  const [sourcePath, setSourcePath] = useState("");
  const [destPath, setDestPath] = useState("");
  const [preview, setPreview] = useState<OperationPreview | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = () => {
    Promise.all([api.recommendations(), api.opsHistory()])
      .then(([r, h]) => {
        setRecs(r);
        setHistory(h);
      })
      .catch((e: Error) => setError(e.message));
  };

  useEffect(loadAll, []);

  const generate = async () => {
    setError(null);
    const items = await api.generateRecommendations();
    setRecs(items);
  };

  const setStatus = async (id: number, status: "accepted" | "dismissed") => {
    await api.updateRecommendationStatus(id, status);
    loadAll();
  };

  const runPreview = async () => {
    setError(null);
    try {
      const p = await api.previewOp(opType, sourcePath, destPath);
      setPreview(p);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const runExecute = async () => {
    setError(null);
    try {
      await api.executeOp(opType, sourcePath, destPath);
      setPreview(null);
      loadAll();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const runUndo = async (id: number) => {
    setError(null);
    try {
      await api.undoOp(id);
      loadAll();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold">Recommendations & Safe Controls</h2>
          <p className="text-sm text-slate-400">
            Advisory organization suggestions plus dry-run previewed, undoable file operations.
          </p>
        </div>
        <button
          onClick={generate}
          className="rounded-lg bg-sky-500 px-4 py-2 text-sm font-medium text-slate-950 hover:bg-sky-400"
        >
          Analyze & Refresh
        </button>
      </div>

      {error && <p className="text-sm text-rose-400">{error}</p>}

      <section className="space-y-3">
        {recs.length === 0 ? (
          <p className="text-sm text-slate-400">
            No recommendations yet. Click &quot;Analyze & Refresh&quot;.
          </p>
        ) : (
          recs.map((r) => (
            <div key={r.id} className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-medium text-white">{r.description}</span>
                <span className="rounded bg-slate-800 px-2 py-0.5 text-xs capitalize text-sky-300">
                  {r.status} · {Math.round(r.confidence * 100)}%
                </span>
              </div>
              <p className="mt-1 text-sm text-slate-300">{r.reason}</p>
              <p className="mt-1 text-xs text-amber-300">Risk: {r.risks}</p>
              {r.status === "pending" && (
                <div className="mt-3 flex gap-2">
                  <button
                    onClick={() => setStatus(r.id, "accepted")}
                    className="rounded bg-emerald-600 px-3 py-1 text-xs font-medium text-white"
                  >
                    Mark Accepted
                  </button>
                  <button
                    onClick={() => setStatus(r.id, "dismissed")}
                    className="rounded bg-slate-700 px-3 py-1 text-xs font-medium text-slate-200"
                  >
                    Dismiss
                  </button>
                </div>
              )}
            </div>
          ))
        )}
      </section>

      <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 space-y-3">
        <h3 className="text-base font-semibold">Safe Operation Preview & Execute</h3>
        <div className="grid gap-3 md:grid-cols-3">
          <select
            value={opType}
            onChange={(e) => setOpType(e.target.value as "move" | "rename" | "mkdir")}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
          >
            <option value="move">Move</option>
            <option value="rename">Rename</option>
            <option value="mkdir">Create Folder</option>
          </select>
          <input
            value={sourcePath}
            onChange={(e) => setSourcePath(e.target.value)}
            placeholder="Source path inside scanned root"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
          />
          {opType !== "mkdir" && (
            <input
              value={destPath}
              onChange={(e) => setDestPath(e.target.value)}
              placeholder="Destination path inside scanned root"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
            />
          )}
        </div>
        <div className="flex gap-2">
          <button
            onClick={runPreview}
            className="rounded-lg border border-sky-500 px-4 py-1.5 text-sm text-sky-300"
          >
            Dry-Run Preview
          </button>
          {preview?.valid && (
            <button
              onClick={runExecute}
              className="rounded-lg bg-emerald-500 px-4 py-1.5 text-sm font-medium text-slate-950"
            >
              Approve & Execute
            </button>
          )}
        </div>
        {preview && (
          <div
            className={`rounded p-3 text-sm ${
              preview.valid ? "bg-emerald-950/40 text-emerald-200" : "bg-rose-950/40 text-rose-200"
            }`}
          >
            {preview.summary} {preview.error ? `(${preview.error})` : ""}
          </div>
        )}
      </section>

      {history.length > 0 && (
        <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h3 className="mb-3 text-base font-semibold">Operation History</h3>
          <ul className="space-y-2 text-sm">
            {history.map((op) => (
              <li
                key={op.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded bg-slate-950/70 px-3 py-2"
              >
                <div className="text-xs">
                  <span className="font-semibold uppercase text-sky-300">{op.operation_type}</span>{" "}
                  {op.source_path} {op.destination_path ? `→ ${op.destination_path}` : ""}
                </div>
                {op.status === "executed" ? (
                  <button
                    onClick={() => runUndo(op.id)}
                    className="rounded bg-amber-500/20 px-2.5 py-1 text-xs text-amber-300 hover:bg-amber-500/30"
                  >
                    Undo
                  </button>
                ) : (
                  <span className="text-xs text-slate-500">Undone</span>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
