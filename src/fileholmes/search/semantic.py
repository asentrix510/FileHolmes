"""Cosine-similarity semantic retrieval over locally stored chunk embeddings."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from fileholmes.search.embeddings import (
    EmbeddingProvider,
    deserialize_vector,
    normalize_rows,
)
from fileholmes.search.keyword import SearchFilters, build_file_filter_sql


@dataclass(frozen=True, slots=True)
class SemanticSearchHit:
    """Single file-level semantic match ranked by best chunk cosine similarity."""

    file_id: int
    path: Path
    name: str
    extension: str
    category: str
    size_bytes: int
    modified_at: str
    score: float
    chunk_id: int
    snippet: str


@dataclass(frozen=True, slots=True)
class SemanticSearchResult:
    """Paginated semantic search response."""

    hits: tuple[SemanticSearchHit, ...]
    total_count: int
    limit: int
    offset: int


def _truncate_excerpt(text: str, max_len: int = 220) -> str:
    compact = " ".join(text.split())
    if len(compact) <= max_len:
        return compact
    return compact[: max_len - 3].rstrip() + "..."


def search_semantic(
    conn: sqlite3.Connection,
    query: str,
    provider: EmbeddingProvider,
    *,
    filters: SearchFilters | None = None,
    limit: int = 20,
    offset: int = 0,
    min_similarity: float = 0.0,
) -> SemanticSearchResult:
    """Rank indexed files by maximum cosine similarity between `query` and chunk vectors."""
    if limit <= 0:
        raise ValueError("limit must be positive")
    if offset < 0:
        raise ValueError("offset must be >= 0")

    stripped = query.strip()
    if not stripped:
        return SemanticSearchResult(hits=(), total_count=0, limit=limit, offset=offset)

    where_sql, filter_params = build_file_filter_sql(filters)

    rows = conn.execute(
        f"""
        SELECT
            f.id AS file_id,
            f.path AS path,
            f.name AS name,
            f.extension AS extension,
            COALESCE(f.category, 'other') AS category,
            f.size AS size,
            f.modified_at AS modified_at,
            dc.id AS chunk_id,
            dc.content AS content,
            ce.vector AS vector
        FROM chunk_embeddings ce
        JOIN document_chunks dc ON dc.id = ce.chunk_id
        JOIN documents d ON d.id = dc.document_id
        JOIN files f ON f.id = d.file_id
        WHERE ce.model_name = ?
          AND {where_sql}
        """,
        [provider.model_name, *filter_params],
    ).fetchall()

    if not rows:
        return SemanticSearchResult(hits=(), total_count=0, limit=limit, offset=offset)

    query_vec = normalize_rows(provider.embed_texts([stripped]))[0]
    matrix = np.vstack([deserialize_vector(bytes(r["vector"])) for r in rows])
    similarities = matrix @ query_vec

    # Deduplicate to each file's best-scoring chunk.
    best_by_file: dict[int, tuple[float, sqlite3.Row]] = {}
    for idx, row in enumerate(rows):
        score = float(similarities[idx])
        if score < min_similarity:
            continue
        file_id = int(row["file_id"])
        prev = best_by_file.get(file_id)
        if prev is None or score > prev[0]:
            best_by_file[file_id] = (score, row)

    ranked = sorted(
        best_by_file.values(),
        key=lambda item: (-item[0], str(item[1]["path"])),
    )
    total_count = len(ranked)
    page = ranked[offset : offset + limit]

    hits = tuple(
        SemanticSearchHit(
            file_id=int(row["file_id"]),
            path=Path(str(row["path"])),
            name=str(row["name"]),
            extension=str(row["extension"]),
            category=str(row["category"]),
            size_bytes=int(row["size"]),
            modified_at=str(row["modified_at"]),
            score=round(score, 4),
            chunk_id=int(row["chunk_id"]),
            snippet=_truncate_excerpt(str(row["content"])),
        )
        for score, row in page
    )
    return SemanticSearchResult(hits=hits, total_count=total_count, limit=limit, offset=offset)
