# FileHolmes

**FileHolmes** is a local-first, AI-assisted file intelligence and organization system for Windows. It indexes selected drives and directories into SQLite (WAL mode), extracts text from documents, runs hybrid keyword + semantic search, detects SHA-256 duplicates and storage hotspots, powers a grounded local RAG assistant via Ollama, and provides dry-run previewed, undoable file operations.

## Core Engineering Principles

1. **Local-first privacy**: Files, embeddings, and derived indexes stay on your machine.
2. **Right tool for the job**: Deterministic algorithms handle metadata, hashing, storage math, and extension classification; AI is used for semantic search, grounded Q&A, and optional contextual document classification.
3. **Safety by design**: Read-only indexing by default; file moves/renames require dry-run preview and explicit approval, with full audit history and undo.
4. **Incremental processing**: Unchanged files are skipped on rescan, re-ingestion, FTS5 sync, and embedding generation.

## Implemented Architecture

```text
React + TypeScript + Tailwind (Vite :5173)
        │  HTTP / REST (proxied /api)
        ▼
FastAPI Backend (:8000)
  ├── Scanner & Metadata Extractor (os.scandir, incremental snapshot diff)
  ├── Intelligence Engine (extension classifier, streaming SHA-256, SQL analytics, projects)
  ├── Document Pipeline (TXT/Code, PyMuPDF PDF, DOCX, XLSX, PPTX, overlapping chunker)
  ├── Hybrid Search Engine (SQLite FTS5 + all-MiniLM-L6-v2 embeddings + RRF + IR eval)
  ├── Grounded RAG Assistant & Classifier (Ollama HTTP client + citation verifier)
  └── Recommendations & Safe File Ops (path-traversal guard, dry-run preview, undo)
        │
        ▼
SQLite Database (WAL mode + FTS5 + float32 BLOB vectors)
```

## Quick Start (Windows / PowerShell)

### 1. Backend Setup & Run

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
uvicorn fileholmes.api.app:create_app --factory --reload --port 8000
```

*(Optional)* Start [Ollama](https://ollama.com) locally (`ollama pull llama3.2:3b`) for AI assistant chat and contextual classification. All scanning, search, analytics, and duplicate detection work without Ollama.

### 2. Frontend Setup & Run

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser.

## Verification

```powershell
# Backend tests & linter
pytest
ruff check src tests

# Frontend typecheck & production bundle
cd frontend
npm run typecheck
npm run build
```

## Documentation

- Product specification: [`prd.md`](prd.md)
- Architecture Decision Records: [`docs/adr/`](docs/adr/)
