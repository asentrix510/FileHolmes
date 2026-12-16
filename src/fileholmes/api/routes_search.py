"""Unified keyword, semantic, and hybrid search route."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Query

from fileholmes.api.deps import DbDep, EmbeddingProviderDep
from fileholmes.api.schemas import SearchHitResponse, SearchResponse
from fileholmes.search import (
    SearchFilters,
    search_hybrid,
    search_keyword,
    search_semantic,
)

router = APIRouter(prefix="/api", tags=["search"])


@router.get("/search", response_model=SearchResponse)
def search_files(
    conn: DbDep,
    provider: EmbeddingProviderDep,
    q: str = Query(default=""),
    mode: Literal["keyword", "semantic", "hybrid"] = Query(default="hybrid"),
    category: str | None = Query(default=None),
    extension: str | None = Query(default=None),
    directory: str | None = Query(default=None),
    min_size: int | None = Query(default=None, ge=0),
    max_size: int | None = Query(default=None, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> SearchResponse:
    filters = SearchFilters(
        extension=extension,
        category=category,
        directory=Path(directory) if directory else None,
        min_size=min_size,
        max_size=max_size,
    )

    if mode == "keyword":
        res = search_keyword(conn, q, filters=filters, limit=limit, offset=offset)
        hits = [
            SearchHitResponse(
                file_id=h.file_id,
                path=str(h.path),
                name=h.name,
                extension=h.extension,
                category=h.category,
                size_bytes=h.size_bytes,
                modified_at=h.modified_at,
                score=h.score,
                snippet=h.snippet,
                matched_in=h.matched_in,
            )
            for h in res.hits
        ]
        total_count = res.total_count
    elif mode == "semantic":
        res = search_semantic(conn, q, provider, filters=filters, limit=limit, offset=offset)
        hits = [
            SearchHitResponse(
                file_id=h.file_id,
                path=str(h.path),
                name=h.name,
                extension=h.extension,
                category=h.category,
                size_bytes=h.size_bytes,
                modified_at=h.modified_at,
                score=h.score,
                snippet=h.snippet,
                matched_in="semantic",
            )
            for h in res.hits
        ]
        total_count = res.total_count
    else:
        res = search_hybrid(conn, q, provider, filters=filters, limit=limit, offset=offset)
        hits = [
            SearchHitResponse(
                file_id=h.file_id,
                path=str(h.path),
                name=h.name,
                extension=h.extension,
                category=h.category,
                size_bytes=h.size_bytes,
                modified_at=h.modified_at,
                score=h.score,
                snippet=h.snippet,
                matched_in=h.matched_in,
            )
            for h in res.hits
        ]
        total_count = res.total_count

    return SearchResponse(
        mode=mode,
        query=q,
        total_count=total_count,
        limit=limit,
        offset=offset,
        hits=hits,
    )
