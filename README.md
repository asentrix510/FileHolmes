# FileHolmes

**FileHolmes** is a local-first, AI-assisted file intelligence and organization system for Windows. It indexes selected drives and directories into SQLite, extracts text from documents, provides hybrid keyword + semantic search, detects duplicates and storage hotspots, and powers a grounded local RAG assistant without uploading personal files to external servers by default.

## Core Engineering Principles

1. **Local-first privacy**: Files and derived indexes stay on your machine.
2. **Right tool for the job**: Deterministic algorithms handle metadata, hashing, storage math, and extension classification; AI is reserved for semantic search, grounded Q&A, and advisory clustering.
3. **Safety by design**: Read-only indexing by default; no destructive filesystem operation without explicit user preview and approval.
4. **Incremental processing**: Unchanged files are skipped on rescan.
5. **Learning-first build**: Every milestone pairs working, tested code with technical notes and interview prep.

## Planned Architecture

```text
React + TypeScript (Vite)
        │  HTTP / REST
        ▼
FastAPI Backend
  ├── Filesystem Scanner & Metadata Extractor
  ├── Deduplication & Storage Analytics
  ├── Document Extractors & Chunker
  ├── Hybrid Search (SQLite FTS5 + Sentence Transformers)
  ├── Grounded RAG Assistant (Ollama)
  └── Advisory Recommendation & Safe Operation Engine
        │
        ▼
SQLite Database (WAL mode)
```

## Development Setup (Windows / PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

Run checks:

```powershell
pytest
ruff check src tests
```

## Documentation & Decisions

- Product specification: [`prd.md`](prd.md)
- Architecture Decision Records: [`docs/adr/`](docs/adr/)
