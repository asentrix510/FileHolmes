"""Search retrieval evaluation suite measuring Precision@K, Recall@K, and MRR."""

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
    EvalQuery,
    evaluate_search,
    index_chunk_embeddings,
    normalize_rows,
    sync_fts_index,
)


class ConceptEmbeddingProvider:
    """Deterministic 5-topic embedding provider modeling synonym/paraphrase overlap."""

    model_name = "concept-eval-5d"
    dimension = 5

    _TOPICS: tuple[tuple[str, ...], ...] = (
        ("cpu", "scheduling", "round robin", "program runs next", "time slice"),
        ("virtual memory", "paging", "ram", "page table", "address"),
        ("salary", "compensation", "pay", "offer", "tax"),
        ("docker", "container", "image", "deployment"),
        ("sqlite", "wal", "database", "transaction", "sql"),
    )

    def embed_texts(self, texts: Sequence[str]) -> np.ndarray:
        matrix: list[list[float]] = []
        for text in texts:
            lower = text.lower()
            vec = [
                1.0 if any(kw in lower for kw in topic_words) else 0.0
                for topic_words in self._TOPICS
            ]
            matrix.append(vec)
        return normalize_rows(np.array(matrix, dtype=np.float32))


def _seed_eval_corpus(workspace: Path) -> None:
    files = {
        "cpu_scheduling.txt": (
            "CPU scheduling picks the next runnable process using round robin time slices."
        ),
        "virtual_memory.txt": (
            "Virtual memory translates logical addresses via a page table in RAM."
        ),
        "offer_letter.txt": "Annual compensation package and monthly salary details.",
        "tax_receipt.txt": "Quarterly income tax filing summary.",
        "docker_guide.md": "Build a lightweight container image for deployment.",
        "sqlite_notes.md": "Enable PRAGMA journal_mode=WAL for concurrent database transactions.",
        "fastapi_app.py": "def health_check():\n    return {'status': 'ok'}\n",
        "pasta_recipe.txt": "Boil water, cook spaghetti, add garlic and olive oil.",
    }
    for name, body in files.items():
        (workspace / name).write_text(body, encoding="utf-8")


EVAL_DATASET: tuple[EvalQuery, ...] = (
    # Exact keyword identifier (semantic provider has no 'health_check' topic!)
    EvalQuery("health_check", frozenset({"fastapi_app.py"})),
    # Exact SQLite config keyword + semantic topic
    EvalQuery("PRAGMA journal_mode WAL", frozenset({"sqlite_notes.md"})),
    # Paraphrased query without exact word "scheduling" or "CPU"
    EvalQuery(
        "how does the system decide which program runs next",
        frozenset({"cpu_scheduling.txt"}),
    ),
    # Synonym query ("pay" vs "salary")
    EvalQuery("monthly pay details", frozenset({"offer_letter.txt"})),
    # Multi-document concept query
    EvalQuery("container deployment", frozenset({"docker_guide.md"})),
)


def test_hybrid_search_outperforms_single_mode_on_eval_dataset(tmp_path: Path) -> None:
    workspace = tmp_path / "corpus"
    workspace.mkdir()
    _seed_eval_corpus(workspace)

    settings = Settings(data_dir=tmp_path / "app")
    conn = connect_db(settings.resolved_db_path)
    provider = ConceptEmbeddingProvider()

    try:
        initialize_schema(conn)
        scan_and_index([workspace], settings, FileRepository(conn))
        ingest_documents(conn)
        sync_fts_index(conn)
        index_chunk_embeddings(conn, provider)

        kw_report = evaluate_search(conn, EVAL_DATASET, mode="keyword", k=3)
        sem_report = evaluate_search(
            conn, EVAL_DATASET, mode="semantic", provider=provider, k=3, min_similarity=0.5
        )
        hyb_report = evaluate_search(
            conn, EVAL_DATASET, mode="hybrid", provider=provider, k=3, min_similarity=0.5
        )

        # Keyword misses paraphrased/synonym queries; semantic misses code identifiers.
        assert kw_report.mean_recall_at_k < 1.0
        assert sem_report.mean_recall_at_k < 1.0

        # Hybrid achieves perfect Recall@3 and MRR across both exact & semantic queries!
        assert hyb_report.mean_recall_at_k == 1.0
        assert hyb_report.mrr == 1.0
        assert hyb_report.mean_recall_at_k > kw_report.mean_recall_at_k
        assert hyb_report.mean_recall_at_k > sem_report.mean_recall_at_k

        with pytest.raises(ValueError):
            evaluate_search(conn, EVAL_DATASET, mode="semantic", provider=None, k=3)
    finally:
        conn.close()
