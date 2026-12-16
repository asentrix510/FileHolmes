import { useState } from "react";
import { api } from "../api/client";

interface SafeDeleteButtonProps {
  path: string;
  requireDuplicate?: boolean;
  onDeleted: (path: string) => void;
  onError: (message: string) => void;
}

export function SafeDeleteButton({
  path,
  requireDuplicate = true,
  onDeleted,
  onError,
}: SafeDeleteButtonProps) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);

  const handleConfirm = async () => {
    setBusy(true);
    try {
      await api.safeDelete(path, requireDuplicate);
      setConfirming(false);
      onDeleted(path);
    } catch (e) {
      onError((e as Error).message);
      setConfirming(false);
    } finally {
      setBusy(false);
    }
  };

  if (confirming) {
    return (
      <span className="inline-flex items-center gap-1.5">
        <button
          type="button"
          onClick={() => void handleConfirm()}
          disabled={busy}
          className="rounded border border-rose-500/60 bg-rose-500/20 px-2.5 py-1 text-xs font-medium text-rose-200 hover:bg-rose-500/30 disabled:opacity-50"
        >
          {busy ? "Moving..." : "Confirm Trash?"}
        </button>
        <button
          type="button"
          onClick={() => setConfirming(false)}
          disabled={busy}
          className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-300 hover:bg-slate-800"
        >
          Cancel
        </button>
      </span>
    );
  }

  return (
    <button
      type="button"
      title="Move this file to the Recycle Bin (recoverable)"
      onClick={() => setConfirming(true)}
      className="rounded border border-rose-500/40 bg-rose-500/10 px-2.5 py-1 text-xs font-medium text-rose-300 hover:bg-rose-500/20"
    >
      Safe Delete
    </button>
  );
}
