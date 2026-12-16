"""Unit and integration tests for cosine semantic search and RRF hybrid search."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np

from fileholmes.config import Settings
from fileholmes.db import FileRepository, connect_db, initialize_schema
from fileholmes.extract import ingest_documents
from fileholmes.scanner import scan_and_index
from fileholmes.search import (
    SearchFilters,
    index_chunk_embeddings,
    normalize_rows,
    search_hybrid,
    search_semantic,
    sync_fts_index,
)


class TopicEmbeddingProvider:
    """Synthetic 3-d topic embeddings: [cpu/scheduling, finance/budget, cooking/recipes]."""

    model_name = "topic-3d"
    dimension = 3

    def embed_texts(self, texts: Sequence[str]) -> np.ndarray:
        rows: list[list[float]] = []
        for text in texts:
            t = text.lower()
            cpu_terms = ("cpu", "scheduling", "process", "quantum")
            fin_terms = ("budget", "invoice", "salary", "expense")
            cook_terms = ("pasta", "recipe", "garlic", "cook")
            cpu_score = 1.0 if any(k in t for k in cpu_terms) else 0.0
            fin_score = 1.0 if any(k in t for k in fin_terms) else 0.0
            cook_score = 1.0 if any(k in t for k in cook_terms) else 0.0
            if cpu_score == 0.0 and fin_score == 0.0 and cook_score == 0.0:
                rows.append([0.1, 0.1, 0.1])
            else:
                rows.append([cpu_score, fin_score, cook_score])
        return normalize_rows(np.array(rows, dtype=np.float32))


def test_semantic_and_hybrid_search_combine_exact_and_meaning_matches(tmp_path: Path) -> None:
    workspace = tmp_path / "docs"
    workspace.mkdir()

    # File 1: Exact keyword AND semantic match for CPU scheduling
    os_both = workspace / "os_both.txt"
    os_both.write_text("CPU scheduling uses round robin time quantum.", encoding="utf-8")

    # File 2: Semantically related (uses "process" and "quantum"), lacks exact word "scheduling"
    os_sem_only = workspace / "kernel_notes.txt"
    os_sem_only.write_text("Each process receives a small execution quantum.", encoding="utf-8")

    # File 3: Unrelated domain
    cooking = workspace / "dinner.txt"
    cooking.write_text("Boil pasta and roast garlic.", encoding="utf-8")

    settings = Settings(data_dir=tmp_path / "app")
    conn = connect_db(settings.resolved_db_path)
    provider = TopicEmbeddingProvider()

    try:
        initialize_schema(conn)
        scan_and_index([workspace], settings, FileRepository(conn))
        ingest_documents(conn)
        sync_fts_index(conn)
        index_chunk_embeddings(conn, provider)

        # 1. Semantic search finds BOTH OS docs for a query phrased with different words.
        sem_res = search_semantic(conn, "CPU process", provider, min_similarity=0.5)
        assert sem_res.total_count == 2
        assert {h.name for h in sem_res.hits} == {"os_both.txt", "kernel_notes.txt"}

        # 2. Hybrid RRF ranks os_both.txt #1 (matched in BOTH keyword & semantic),
        #    while still surfacing kernel_notes.txt (semantic only)!
        hyb_res = search_hybrid(conn, "CPU scheduling", provider, min_similarity=0.5)
        assert hyb_res.total_count == 2
        assert hyb_res.hits[0].name == "os_both.txt"
        assert hyb_res.hits[0].matched_in == "both"
        assert hyb_res.hits[0].keyword_rank is not None
        assert hyb_res.hits[0].semantic_rank is not None

        assert hyb_res.hits[1].name == "kernel_notes.txt"
        assert hyb_res.hits[1].matched_in == "semantic"

        # 3. Filters apply cleanly to semantic & hybrid search too.
        filtered = search_hybrid(
            conn,
            "CPU scheduling",
            provider,
            filters=SearchFilters(extension=".pdf"),
            min_similarity=0.5,
        )
        assert filtered.total_count == 0
    finally:
        conn.close()
