"""Unit tests for M3 schema tables and BaseExtractor registry routing."""

from __future__ import annotations

from pathlib import Path

from fileholmes.db import connect_db, initialize_schema
from fileholmes.extract import BaseExtractor, ExtractionResult, ExtractorRegistry


class _DummyTxtExtractor(BaseExtractor):
    supported_extensions = frozenset({".txt"})

    def extract(self, path: Path) -> ExtractionResult:
        return ExtractionResult(status="extracted", text=path.read_text(encoding="utf-8"))


def test_documents_and_chunks_tables_cascade_on_delete(tmp_path: Path) -> None:
    conn = connect_db(tmp_path / "m3.db")
    try:
        initialize_schema(conn)
        with conn:
            conn.execute(
                """
                INSERT INTO files (path, name, extension, size, modified_at, indexed_at)
                VALUES ('C:\\a.txt', 'a.txt', '.txt', 5, '2026-01-01', '2026-01-01')
                """
            )
            file_id = conn.execute("SELECT id FROM files").fetchone()["id"]
            conn.execute(
                """
                INSERT INTO documents (file_id, extracted_text, extraction_status,
                                       source_modified_at, extracted_at)
                VALUES (?, 'hello world', 'extracted', '2026-01-01', '2026-01-01')
                """,
                (file_id,),
            )
            doc_id = conn.execute("SELECT id FROM documents").fetchone()["id"]
            conn.execute(
                """
                INSERT INTO document_chunks (document_id, chunk_index, content, token_count)
                VALUES (?, 0, 'hello world', 2)
                """,
                (doc_id,),
            )

        assert conn.execute("SELECT COUNT(*) FROM document_chunks").fetchone()[0] == 1

        with conn:
            conn.execute("DELETE FROM files WHERE id = ?", (file_id,))

        assert conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM document_chunks").fetchone()[0] == 0
    finally:
        conn.close()


def test_extractor_registry_routes_supported_and_unsupported_files(tmp_path: Path) -> None:
    note = tmp_path / "note.TXT"
    note.write_text("hello", encoding="utf-8")
    binary = tmp_path / "image.png"
    binary.write_bytes(b"\x89PNG")

    registry = ExtractorRegistry((_DummyTxtExtractor(),))

    assert registry.extract(note) == ExtractionResult(status="extracted", text="hello")
    assert registry.extract(binary) == ExtractionResult(status="unsupported")
