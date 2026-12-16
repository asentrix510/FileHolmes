"""Keyword, semantic, and hybrid search modules."""

from fileholmes.search.embeddings import (
    DEFAULT_EMBEDDING_MODEL,
    EmbeddingProvider,
    EmbeddingSyncSummary,
    SentenceTransformerProvider,
    deserialize_vector,
    index_chunk_embeddings,
    normalize_rows,
    serialize_vector,
)
from fileholmes.search.eval import EvalQuery, EvalReport, QueryMetrics, SearchMode, evaluate_search
from fileholmes.search.fts import FtsSyncSummary, sync_fts_index
from fileholmes.search.hybrid import HybridSearchHit, HybridSearchResult, search_hybrid
from fileholmes.search.keyword import (
    KeywordSearchHit,
    KeywordSearchResult,
    SearchFilters,
    build_file_filter_sql,
    build_fts_query,
    search_keyword,
)
from fileholmes.search.semantic import (
    SemanticSearchHit,
    SemanticSearchResult,
    search_semantic,
)

__all__ = [
    "DEFAULT_EMBEDDING_MODEL",
    "EmbeddingProvider",
    "EmbeddingSyncSummary",
    "EvalQuery",
    "EvalReport",
    "FtsSyncSummary",
    "HybridSearchHit",
    "HybridSearchResult",
    "KeywordSearchHit",
    "KeywordSearchResult",
    "QueryMetrics",
    "SearchFilters",
    "SearchMode",
    "SemanticSearchHit",
    "SemanticSearchResult",
    "SentenceTransformerProvider",
    "build_file_filter_sql",
    "build_fts_query",
    "deserialize_vector",
    "evaluate_search",
    "index_chunk_embeddings",
    "normalize_rows",
    "search_hybrid",
    "search_keyword",
    "search_semantic",
    "serialize_vector",
    "sync_fts_index",
]
