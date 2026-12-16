"""End-to-end integration tests for Milestone 3 document ingestion and chunking."""

from __future__ import annotations

import os
from pathlib import Path

import docx
import pymupdf

from fileholmes.config import Settings
from fileholmes.db import FileRepository, connect_db, initialize_schema
from fileholmes.extract import ingest_documents
from fileholmes.scanner import scan_and_index


def test_end_to_end_scan_extract_chunk_and_incremental_reingest(tmp_path: Path) -> None:
    workspace = tmp_path / "docs"
    workspace.mkdir()

    notes = workspace / "notes.txt"
    notes.write_text("Virtual memory maps pages to frames.\n" * 15, encoding="utf-8")

    code = workspace / "app.py"
    code.write_text("def schedule():\n    return 'round_robin'\n", encoding="utf-8")

    pdf_ok = workspace / "os_notes.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "CPU scheduling preemptive vs non-preemptive")
    doc.save(pdf_ok)
    doc.close()

    pdf_scan = workspace / "scanned.pdf"
    doc_scan = pymupdf.open()
    doc_scan.new_page()
    doc_scan.save(pdf_scan)
    doc_scan.close()

    word_doc = workspace / "resume.docx"
    wdoc = docx.Document()
    wdoc.add_paragraph("Backend Engineer skilled in Python and SQLite")
    wdoc.save(str(word_doc))

    (workspace / "photo.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (workspace / "broken.pdf").write_bytes(b"corrupted pdf bytes")

    settings = Settings(data_dir=tmp_path / "app")
    conn = connect_db(settings.resolved_db_path)

    try:
        initialize_schema(conn)
        repo = FileRepository(conn)
        scan_and_index([workspace], settings, repo)

        first = ingest_documents(conn, max_chars=180, overlap_chars=30)
        assert first.processed == 7
        assert first.extracted == 4
        assert first.needs_ocr == 1
        assert first.unsupported == 1
        assert first.failed == 1
        assert first.chunks_created >= 5

        # Re-running with zero changes must skip all already-processed files.
        second = ingest_documents(conn, max_chars=180, overlap_chars=30)
        assert second.processed == 0

        # Modify `notes.txt` (bump size + mtime) and delete `app.py`.
        notes.write_text("Updated disk scheduling notes: SCAN and C-SCAN.\n", encoding="utf-8")
        new_ts = notes.stat().st_mtime + 10
        os.utime(notes, (new_ts, new_ts))
        code.unlink()

        scan_and_index([workspace], settings, repo)
        third = ingest_documents(conn, max_chars=180, overlap_chars=30)
        assert third.cleaned_deleted == 1
        assert third.processed == 1
        assert third.extracted == 1

        # Verify updated chunk content is linked to `notes.txt` and `app.py` chunks are gone.
        notes_chunks = conn.execute(
            """
            SELECT dc.content
            FROM document_chunks dc
            JOIN documents d ON d.id = dc.document_id
            JOIN files f ON f.id = d.file_id
            WHERE f.name = 'notes.txt'
            """
        ).fetchall()
        assert len(notes_chunks) == 1
        assert "C-SCAN" in notes_chunks[0]["content"]

        app_docs = conn.execute(
            """
            SELECT COUNT(*) FROM documents d
            JOIN files f ON f.id = d.file_id
            WHERE f.name = 'app.py'
            """
        ).fetchone()[0]
        assert app_docs == 0
    finally:
        conn.close()
