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
from fileholmes.search.fts import FtsSyncSummary, sync_fts_index
from fileholmes.search.keyword import (
    KeywordSearchHit,
    KeywordSearchResult,
    SearchFilters,
    build_fts_query,
    search_keyword,
)

__all__ = [
    "DEFAULT_EMBEDDING_MODEL",
    "EmbeddingProvider",
    "EmbeddingSyncSummary",
    "FtsSyncSummary",
    "KeywordSearchHit",
    "KeywordSearchResult",
    "SearchFilters",
    "SentenceTransformerProvider",
    "build_fts_query",
    "deserialize_vector",
    "index_chunk_embeddings",
    "normalize_rows",
    "search_keyword",
    "serialize_vector",
    "sync_fts_index",
]
