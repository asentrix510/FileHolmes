import { FormEvent, useEffect, useState } from "react";
import { api } from "../api/client";
import type { AssistantChatResponse, AssistantStatusResponse } from "../api/types";

interface ChatTurn {
  question: string;
  response: AssistantChatResponse;
}

export function AssistantPage() {
  const [status, setStatus] = useState<AssistantStatusResponse | null>(null);
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.assistantStatus().then(setStatus).catch(() => setStatus(null));
  }, []);

  const ask = async (e: FormEvent) => {
    e.preventDefault();
    if (!question.trim()) return;
    const q = question.trim();
    setLoading(true);
    setError(null);
    try {
      const response = await api.assistantChat(q);
      setTurns((prev) => [...prev, { question: q, response }]);
      setQuestion("");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold">AI Assistant</h2>
          <p className="text-sm text-slate-400">
            Grounded Q&A backed by local SQLite retrieval and citation verification.
          </p>
        </div>
        {status && (
          <span
            className={`rounded-full px-3 py-1 text-xs font-medium ${
              status.available
                ? "bg-emerald-500/15 text-emerald-300"
                : "bg-amber-500/15 text-amber-300"
            }`}
          >
            {status.available ? `Ollama online (${status.model})` : "Ollama offline (file fallback)"}
          </span>
        )}
      </div>

      <div className="space-y-4">
        {turns.length === 0 && (
          <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-6 text-sm text-slate-400">
            Try asking: &quot;Find my operating systems notes&quot; or &quot;What does my architecture
            doc say?&quot;
          </div>
        )}
        {turns.map((turn, idx) => (
          <div key={idx} className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <div className="text-sm font-semibold text-sky-300">You: {turn.question}</div>
            <div className="whitespace-pre-wrap text-sm text-slate-100">{turn.response.answer}</div>
            {turn.response.unverified_warnings.length > 0 && (
              <div className="rounded bg-amber-950/40 p-2 text-xs text-amber-300">
                {turn.response.unverified_warnings.join(" | ")}
              </div>
            )}
            {turn.response.citations.length > 0 && (
              <div className="space-y-2 border-t border-slate-800 pt-3">
                <div className="text-xs font-medium uppercase text-slate-400">
                  Verified File References
                </div>
                {turn.response.citations.map((c) => (
                  <div key={c.file_id} className="rounded bg-slate-950/80 p-2 text-xs">
                    <div className="font-medium text-slate-200">
                      [{c.source_index}] {c.name}
                    </div>
                    <div className="break-all text-slate-400">{c.path}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>

      {error && <p className="text-sm text-rose-400">{error}</p>}

      <form onSubmit={ask} className="flex gap-3">
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask a question about your indexed files..."
          className="flex-1 rounded-lg border border-slate-700 bg-slate-900 px-4 py-2 text-sm text-white"
        />
        <button
          type="submit"
          disabled={loading}
          className="rounded-lg bg-sky-500 px-5 py-2 text-sm font-medium text-slate-950 hover:bg-sky-400 disabled:opacity-50"
        >
          {loading ? "Thinking..." : "Ask"}
        </button>
      </form>
    </div>
  );
}
