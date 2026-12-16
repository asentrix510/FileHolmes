"""Unit tests for RAG context budget packing and post-generation citation verification."""

from __future__ import annotations

from pathlib import Path

from fileholmes.config import Settings
from fileholmes.db import FileRepository, connect_db, initialize_schema
from fileholmes.extract import ingest_documents
from fileholmes.llm import build_rag_context, verify_citations
from fileholmes.scanner import scan_and_index
from fileholmes.search import sync_fts_index


def test_build_rag_context_enforces_budget_and_verify_citations_flags_hallucinations(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "notes"
    workspace.mkdir()
    doc1 = workspace / "os_notes.txt"
    doc2 = workspace / "db_notes.txt"
    doc1.write_text("CPU scheduling uses round robin. " * 25, encoding="utf-8")
    doc2.write_text("CPU affinity binds processes to cores. " * 25, encoding="utf-8")

    settings = Settings(data_dir=tmp_path / "app")
    conn = connect_db(settings.resolved_db_path)
    try:
        initialize_schema(conn)
        scan_and_index([workspace], settings, FileRepository(conn))
        ingest_documents(conn)
        sync_fts_index(conn)

        sources, context = build_rag_context(
            conn, "CPU", max_context_chars=500, top_k=5
        )
        assert len(sources) == 1  # second source trimmed by character budget
        assert len(context) <= 500

        # Valid [1] citation passes; [99] and fake Windows path are caught as unverified.
        hallucinated = (
            "Round robin is explained in [1] and also in [99] "
            r"at C:\FakeFolder\made_up_file.pdf."
        )
        cited, warnings = verify_citations(conn, hallucinated, sources)
        assert [c.file_id for c in cited] == [sources[0].file_id]
        assert len(warnings) == 2
        assert any("[99]" in w for w in warnings)
        assert any("made_up_file.pdf" in w for w in warnings)
    finally:
        conn.close()
