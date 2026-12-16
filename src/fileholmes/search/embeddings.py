"""Embedding generation (Sentence Transformers) and local SQLite vector storage."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

import numpy as np

DEFAULT_EMBEDDING_MODEL = "all-MiniLM-L6-v2"


class EmbeddingProvider(Protocol):
    """Interface for text-to-vector embedding models (real or test fake)."""

    @property
    def model_name(self) -> str: ...

    @property
    def dimension(self) -> int: ...

    def embed_texts(self, texts: Sequence[str]) -> np.ndarray:
        """Encode `texts` into a 2D `float32` L2-normalized array of shape `(N, dimension)`."""
        ...


def normalize_rows(vectors: np.ndarray) -> np.ndarray:
    """L2-normalize each row vector safely (zero vectors stay zeros instead of NaN)."""
    arr = np.asarray(vectors, dtype=np.float32)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    safe_norms = np.where(norms > 0, norms, 1.0)
    return (arr / safe_norms).astype(np.float32, copy=False)


def serialize_vector(vector: np.ndarray) -> bytes:
    """Convert a 1D float32 numpy array into compact bytes for SQLite BLOB storage."""
    return np.asarray(vector, dtype=np.float32).tobytes()


def deserialize_vector(blob: bytes) -> np.ndarray:
    """Restore a 1D float32 numpy array from SQLite BLOB bytes."""
    return np.frombuffer(blob, dtype=np.float32)


class SentenceTransformerProvider:
    """Lazy-loading local Sentence Transformers embedding provider."""

    def __init__(self, model_name: str = DEFAULT_EMBEDDING_MODEL) -> None:
        self._model_name = model_name
        self._model: Any | None = None
        self._dimension: int | None = None

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimension(self) -> int:
        if self._dimension is None:
            model = self._get_model()
            dim = model.get_sentence_embedding_dimension()
            self._dimension = int(dim)
        return self._dimension

    def _get_model(self) -> Any:
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self._model_name)
        return self._model

    def embed_texts(self, texts: Sequence[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, self.dimension), dtype=np.float32)
        model = self._get_model()
        raw = model.encode(
            list(texts),
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return normalize_rows(raw)


@dataclass(frozen=True, slots=True)
class EmbeddingSyncSummary:
    """Counts summarizing one incremental chunk-embedding pass."""

    chunks_embedded: int
    model_name: str


def index_chunk_embeddings(
    conn: sqlite3.Connection,
    provider: EmbeddingProvider,
    *,
    batch_size: int = 64,
) -> EmbeddingSyncSummary:
    """Generate and persist embeddings only for indexed chunks missing this model."""
    if batch_size <= 0:
        raise ValueError("batch_size must be positive")

    pending = conn.execute(
        """
        SELECT dc.id AS chunk_id, dc.content AS content
        FROM document_chunks dc
        JOIN documents d ON d.id = dc.document_id
        JOIN files f ON f.id = d.file_id
        WHERE f.scan_status = 'indexed'
          AND NOT EXISTS (
              SELECT 1 FROM chunk_embeddings ce
              WHERE ce.chunk_id = dc.id AND ce.model_name = ?
          )
        ORDER BY dc.id ASC
        """,
        (provider.model_name,),
    ).fetchall()

    if not pending:
        return EmbeddingSyncSummary(chunks_embedded=0, model_name=provider.model_name)

    total_embedded = 0
    now_iso = datetime.now(tz=UTC).isoformat()

    for start in range(0, len(pending), batch_size):
        batch = pending[start : start + batch_size]
        texts = [str(row["content"]) for row in batch]
        vectors = normalize_rows(provider.embed_texts(texts))

        insert_rows = [
            (
                int(row["chunk_id"]),
                provider.model_name,
                int(vectors.shape[1]),
                serialize_vector(vectors[idx]),
                now_iso,
            )
            for idx, row in enumerate(batch)
        ]

        with conn:
            conn.executemany(
                """
                INSERT INTO chunk_embeddings (chunk_id, model_name, dimension, vector, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(chunk_id, model_name) DO UPDATE SET
                    dimension = excluded.dimension,
                    vector = excluded.vector,
                    created_at = excluded.created_at
                """,
                insert_rows,
            )
        total_embedded += len(insert_rows)

    return EmbeddingSyncSummary(chunks_embedded=total_embedded, model_name=provider.model_name)
