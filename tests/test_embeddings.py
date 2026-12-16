"""Unit and integration tests for local vector storage and incremental chunk embeddings."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pytest

from fileholmes.config import Settings
from fileholmes.db import FileRepository, connect_db, initialize_schema
from fileholmes.extract import ingest_documents
from fileholmes.scanner import scan_and_index
from fileholmes.search import (
    deserialize_vector,
    index_chunk_embeddings,
    normalize_rows,
    serialize_vector,
)


class FakeEmbeddingProvider:
    """Deterministic 4-d embedding fake so tests run fast and offline."""

    model_name = "fake-mini-4d"
    dimension = 4

    def embed_texts(self, texts: Sequence[str]) -> np.ndarray:
        rows = []
        for text in texts:
            lower = text.lower()
            rows.append(
                [
                    1.0 if "cpu" in lower or "scheduling" in lower else 0.1,
                    1.0 if "memory" in lower or "paging" in lower else 0.1,
                    1.0 if "python" in lower else 0.1,
                    float(len(text) % 7) + 0.1,
                ]
            )
        return normalize_rows(np.array(rows, dtype=np.float32))


def test_vector_serialization_and_normalization_roundtrip() -> None:
    raw = np.array([[3.0, 4.0, 0.0], [0.0, 0.0, 0.0]], dtype=np.float32)
    normed = normalize_rows(raw)

    assert np.isclose(np.linalg.norm(normed[0]), 1.0)
    assert np.all(normed[1] == 0.0)  # zero vector doesn't turn into NaN

    blob = serialize_vector(normed[0])
    restored = deserialize_vector(blob)
    assert np.allclose(restored, normed[0])


def test_index_chunk_embeddings_is_incremental_and_cascades_on_delete(tmp_path: Path) -> None:
    workspace = tmp_path / "docs"
    workspace.mkdir()
    note1 = workspace / "os.txt"
    note2 = workspace / "py.txt"
    note1.write_text("CPU scheduling and memory paging notes.", encoding="utf-8")
    note2.write_text("Python FastAPI backend notes.", encoding="utf-8")

    settings = Settings(data_dir=tmp_path / "app")
    conn = connect_db(settings.resolved_db_path)
    provider = FakeEmbeddingProvider()

    try:
        initialize_schema(conn)
        repo = FileRepository(conn)
        scan_and_index([workspace], settings, repo)
        ingest_documents(conn)

        first = index_chunk_embeddings(conn, provider, batch_size=1)
        assert first.chunks_embedded == 2
        assert first.model_name == "fake-mini-4d"
        assert conn.execute("SELECT COUNT(*) FROM chunk_embeddings").fetchone()[0] == 2

        # Second run skips already-embedded chunks.
        second = index_chunk_embeddings(conn, provider, batch_size=64)
        assert second.chunks_embedded == 0

        # Deleting a file and re-ingesting cascades to chunk_embeddings.
        note2.unlink()
        scan_and_index([workspace], settings, repo)
        ingest_documents(conn)
        assert conn.execute("SELECT COUNT(*) FROM chunk_embeddings").fetchone()[0] == 1

        with pytest.raises(ValueError):
            index_chunk_embeddings(conn, provider, batch_size=0)
    finally:
        conn.close()
