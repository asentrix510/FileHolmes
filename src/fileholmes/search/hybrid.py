"""Hybrid search combining FTS5 keyword retrieval and semantic embeddings via RRF."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from fileholmes.search.embeddings import EmbeddingProvider
from fileholmes.search.keyword import SearchFilters, search_keyword
from fileholmes.search.semantic import search_semantic


@dataclass(frozen=True, slots=True)
class HybridSearchHit:
    """Merged keyword + semantic search result scored with Reciprocal Rank Fusion."""

    file_id: int
    path: Path
    name: str
    extension: str
    category: str
    size_bytes: int
    modified_at: str
    score: float
    snippet: str | None
    matched_in: str  # "keyword", "semantic", or "both"
    keyword_rank: int | None
    semantic_rank: int | None


@dataclass(frozen=True, slots=True)
class HybridSearchResult:
    """Paginated hybrid search response."""

    hits: tuple[HybridSearchHit, ...]
    total_count: int
    limit: int
    offset: int


def search_hybrid(
    conn: sqlite3.Connection,
    query: str,
    provider: EmbeddingProvider | None = None,
    *,
    filters: SearchFilters | None = None,
    limit: int = 20,
    offset: int = 0,
    rrf_k: int = 60,
    keyword_weight: float = 1.0,
    semantic_weight: float = 1.0,
    min_similarity: float = 0.15,
    require_all_keywords: bool = True,
    strip_stopwords: bool = False,
) -> HybridSearchResult:
    """Fuse keyword (BM25) and semantic (cosine) rankings using Reciprocal Rank Fusion.

    RRF uses rank positions `weight / (k + rank)` instead of raw scores so unbounded
    BM25 scores and bounded cosine similarities combine without fragile scaling.
    """
    if limit <= 0:
        raise ValueError("limit must be positive")
    if offset < 0:
        raise ValueError("offset must be >= 0")
    if rrf_k <= 0:
        raise ValueError("rrf_k must be positive")

    candidate_pool = max(100, (offset + limit) * 3)
    kw_res = search_keyword(
        conn,
        query,
        filters=filters,
        limit=candidate_pool,
        offset=0,
        require_all=require_all_keywords,
        strip_stopwords=strip_stopwords,
    )

    sem_hits = ()
    if provider is not None and query.strip():
        sem_res = search_semantic(
            conn,
            query,
            provider,
            filters=filters,
            limit=candidate_pool,
            offset=0,
            min_similarity=min_similarity,
        )
        sem_hits = sem_res.hits

    # Accumulate metadata, best snippet, and RRF scores per file_id.
    acc: dict[int, dict[str, object]] = {}

    for rank, hit in enumerate(kw_res.hits, start=1):
        rrf_contrib = keyword_weight / (rrf_k + rank)
        acc[hit.file_id] = {
            "file_id": hit.file_id,
            "path": hit.path,
            "name": hit.name,
            "extension": hit.extension,
            "category": hit.category,
            "size_bytes": hit.size_bytes,
            "modified_at": hit.modified_at,
            "score": rrf_contrib,
            "snippet": hit.snippet,
            "keyword_rank": rank,
            "semantic_rank": None,
        }

    for rank, hit in enumerate(sem_hits, start=1):
        rrf_contrib = semantic_weight / (rrf_k + rank)
        entry = acc.get(hit.file_id)
        if entry is None:
            acc[hit.file_id] = {
                "file_id": hit.file_id,
                "path": hit.path,
                "name": hit.name,
                "extension": hit.extension,
                "category": hit.category,
                "size_bytes": hit.size_bytes,
                "modified_at": hit.modified_at,
                "score": rrf_contrib,
                "snippet": hit.snippet,
                "keyword_rank": None,
                "semantic_rank": rank,
            }
        else:
            entry["score"] = float(entry["score"]) + rrf_contrib  # type: ignore[arg-type]
            entry["semantic_rank"] = rank
            if entry["snippet"] is None:
                entry["snippet"] = hit.snippet

    merged = sorted(
        acc.values(),
        key=lambda item: (-float(item["score"]), str(item["path"])),  # type: ignore[arg-type]
    )
    total_count = len(merged)
    page = merged[offset : offset + limit]

    hits = tuple(
        HybridSearchHit(
            file_id=int(item["file_id"]),  # type: ignore[arg-type]
            path=item["path"],  # type: ignore[arg-type]
            name=str(item["name"]),
            extension=str(item["extension"]),
            category=str(item["category"]),
            size_bytes=int(item["size_bytes"]),  # type: ignore[arg-type]
            modified_at=str(item["modified_at"]),
            score=round(float(item["score"]), 6),  # type: ignore[arg-type]
            snippet=str(item["snippet"]) if item["snippet"] is not None else None,
            matched_in=(
                "both"
                if item["keyword_rank"] is not None and item["semantic_rank"] is not None
                else ("keyword" if item["keyword_rank"] is not None else "semantic")
            ),
            keyword_rank=item["keyword_rank"],  # type: ignore[arg-type]
            semantic_rank=item["semantic_rank"],  # type: ignore[arg-type]
        )
        for item in page
    )
    return HybridSearchResult(hits=hits, total_count=total_count, limit=limit, offset=offset)
