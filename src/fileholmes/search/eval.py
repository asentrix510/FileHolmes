"""Offline Information Retrieval evaluation metrics (Precision@K, Recall@K, MRR)."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from fileholmes.search.embeddings import EmbeddingProvider
from fileholmes.search.hybrid import search_hybrid
from fileholmes.search.keyword import search_keyword
from fileholmes.search.semantic import search_semantic

SearchMode = Literal["keyword", "semantic", "hybrid"]


@dataclass(frozen=True, slots=True)
class EvalQuery:
    """Labeled benchmark query with its ground-truth expected filenames."""

    query: str
    expected_filenames: frozenset[str]


@dataclass(frozen=True, slots=True)
class QueryMetrics:
    """IR metrics measured for one evaluation query at cutoff `k`."""

    query: str
    precision_at_k: float
    recall_at_k: float
    reciprocal_rank: float
    retrieved_filenames: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class EvalReport:
    """Aggregate IR benchmark report across all labeled queries."""

    mode: SearchMode
    k: int
    mean_precision_at_k: float
    mean_recall_at_k: float
    mrr: float
    per_query: tuple[QueryMetrics, ...]


def evaluate_search(
    conn: sqlite3.Connection,
    queries: Sequence[EvalQuery],
    *,
    mode: SearchMode = "hybrid",
    provider: EmbeddingProvider | None = None,
    k: int = 3,
    min_similarity: float = 0.0,
) -> EvalReport:
    """Run labeled `queries` in `mode` and compute Precision@K, Recall@K, and MRR."""
    if k <= 0:
        raise ValueError("k must be positive")
    if not queries:
        raise ValueError("queries must not be empty")
    if mode in ("semantic", "hybrid") and provider is None:
        raise ValueError(f"provider is required for mode={mode!r}")

    per_query: list[QueryMetrics] = []

    for item in queries:
        if mode == "keyword":
            retrieved = tuple(
                h.name for h in search_keyword(conn, item.query, limit=k).hits
            )
        elif mode == "semantic":
            assert provider is not None
            retrieved = tuple(
                h.name
                for h in search_semantic(
                    conn, item.query, provider, limit=k, min_similarity=min_similarity
                ).hits
            )
        else:
            retrieved = tuple(
                h.name
                for h in search_hybrid(
                    conn, item.query, provider, limit=k, min_similarity=min_similarity
                ).hits
            )

        top_k = retrieved[:k]
        relevant_hits = sum(1 for name in top_k if name in item.expected_filenames)
        precision = relevant_hits / k
        recall = (
            relevant_hits / len(item.expected_filenames)
            if item.expected_filenames
            else 0.0
        )

        rr = 0.0
        for rank, name in enumerate(top_k, start=1):
            if name in item.expected_filenames:
                rr = 1.0 / rank
                break

        per_query.append(
            QueryMetrics(
                query=item.query,
                precision_at_k=round(precision, 4),
                recall_at_k=round(recall, 4),
                reciprocal_rank=round(rr, 4),
                retrieved_filenames=top_k,
            )
        )

    count = len(per_query)
    return EvalReport(
        mode=mode,
        k=k,
        mean_precision_at_k=round(sum(m.precision_at_k for m in per_query) / count, 4),
        mean_recall_at_k=round(sum(m.recall_at_k for m in per_query) / count, 4),
        mrr=round(sum(m.reciprocal_rank for m in per_query) / count, 4),
        per_query=tuple(per_query),
    )
