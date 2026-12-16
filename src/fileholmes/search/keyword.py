"""SQLite FTS5 keyword search with safe query escaping, metadata filters, and pagination."""

from __future__ import annotations

import os
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

_TOKEN_RE = re.compile(r"[^\W_]+", flags=re.UNICODE)
_STOP_WORDS: frozenset[str] = frozenset(
    {
        "a",
        "about",
        "an",
        "and",
        "are",
        "can",
        "did",
        "do",
        "does",
        "explain",
        "find",
        "for",
        "how",
        "in",
        "is",
        "it",
        "its",
        "me",
        "my",
        "of",
        "on",
        "or",
        "please",
        "show",
        "tell",
        "that",
        "the",
        "this",
        "to",
        "was",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "with",
        "work",
    }
)


@dataclass(frozen=True, slots=True)
class SearchFilters:
    """Optional metadata constraints applied to keyword and hybrid searches."""

    extension: str | None = None
    category: str | None = None
    directory: Path | None = None
    min_size: int | None = None
    max_size: int | None = None
    modified_after: str | None = None
    modified_before: str | None = None


@dataclass(frozen=True, slots=True)
class KeywordSearchHit:
    """Single file-level keyword search result with score and optional snippet."""

    file_id: int
    path: Path
    name: str
    extension: str
    category: str
    size_bytes: int
    modified_at: str
    score: float
    snippet: str | None
    matched_in: str  # "filename", "content", or "both"


@dataclass(frozen=True, slots=True)
class KeywordSearchResult:
    """Paginated keyword search response."""

    hits: tuple[KeywordSearchHit, ...]
    total_count: int
    limit: int
    offset: int


def build_fts_query(
    raw_query: str,
    *,
    prefix_last: bool = True,
    require_all: bool = True,
    strip_stopwords: bool = False,
) -> str | None:
    """Convert raw user text into a safe FTS5 MATCH query without syntax errors.

    Quotes each alphanumeric token so characters like `-`, `:`, `+`, or `C++`
    never trigger FTS5 operator syntax errors.
    """
    tokens = _TOKEN_RE.findall(raw_query)
    if strip_stopwords:
        filtered = [tok for tok in tokens if tok.lower() not in _STOP_WORDS]
        if filtered:
            tokens = filtered
    if not tokens:
        return None
    parts = [f'"{tok}"' for tok in tokens]
    if prefix_last and len(parts[-1]) >= 4:  # at least 2 chars inside quotes
        parts[-1] = f"{parts[-1]}*"
    separator = " " if require_all else " OR "
    return separator.join(parts)


def build_file_filter_sql(filters: SearchFilters | None) -> tuple[str, list[object]]:
    """Build SQL WHERE clauses and bound params for `files f` metadata filters."""
    clauses = ["f.scan_status = 'indexed'"]
    params: list[object] = []

    if filters is None:
        return " AND ".join(clauses), params

    if filters.extension:
        ext = filters.extension.strip().lower()
        if not ext.startswith("."):
            ext = f".{ext}"
        clauses.append("f.extension = ?")
        params.append(ext)

    if filters.category:
        clauses.append("LOWER(COALESCE(f.category, 'other')) = ?")
        params.append(filters.category.strip().lower())

    if filters.directory is not None:
        norm_dir = str(filters.directory.expanduser().resolve())
        prefix = norm_dir if norm_dir.endswith(os.sep) else f"{norm_dir}{os.sep}"
        clauses.append("(f.path = ? OR substr(f.path, 1, ?) = ?)")
        params.extend([norm_dir, len(prefix), prefix])

    if filters.min_size is not None:
        clauses.append("f.size >= ?")
        params.append(filters.min_size)

    if filters.max_size is not None:
        clauses.append("f.size <= ?")
        params.append(filters.max_size)

    if filters.modified_after:
        clauses.append("f.modified_at >= ?")
        params.append(filters.modified_after)

    if filters.modified_before:
        clauses.append("f.modified_at <= ?")
        params.append(filters.modified_before)

    return " AND ".join(clauses), params


def _has_any_filter(filters: SearchFilters | None) -> bool:
    if filters is None:
        return False
    return any(
        [
            filters.extension,
            filters.category,
            filters.directory is not None,
            filters.min_size is not None,
            filters.max_size is not None,
            filters.modified_after,
            filters.modified_before,
        ]
    )


def search_keyword(
    conn: sqlite3.Connection,
    query: str,
    *,
    filters: SearchFilters | None = None,
    limit: int = 20,
    offset: int = 0,
    require_all: bool = True,
    strip_stopwords: bool = False,
) -> KeywordSearchResult:
    """Search filenames, metadata, and chunk contents using SQLite FTS5 BM25 ranking."""
    if limit <= 0:
        raise ValueError("limit must be positive")
    if offset < 0:
        raise ValueError("offset must be >= 0")

    where_sql, filter_params = build_file_filter_sql(filters)
    stripped = query.strip()

    # Empty query with active filters browses matching files sorted by modified_at.
    if not stripped:
        if not _has_any_filter(filters):
            return KeywordSearchResult(hits=(), total_count=0, limit=limit, offset=offset)
        total = int(
            conn.execute(
                f"SELECT COUNT(*) AS cnt FROM files f WHERE {where_sql}",
                filter_params,
            ).fetchone()["cnt"]
        )
        rows = conn.execute(
            f"""
            SELECT f.id, f.path, f.name, f.extension,
                   COALESCE(f.category, 'other') AS category,
                   f.size, f.modified_at
            FROM files f
            WHERE {where_sql}
            ORDER BY f.modified_at DESC, f.path ASC
            LIMIT ? OFFSET ?
            """,
            [*filter_params, limit, offset],
        ).fetchall()
        hits = tuple(
            KeywordSearchHit(
                file_id=int(r["id"]),
                path=Path(str(r["path"])),
                name=str(r["name"]),
                extension=str(r["extension"]),
                category=str(r["category"]),
                size_bytes=int(r["size"]),
                modified_at=str(r["modified_at"]),
                score=0.0,
                snippet=None,
                matched_in="filter",
            )
            for r in rows
        )
        return KeywordSearchResult(hits=hits, total_count=total, limit=limit, offset=offset)

    fts_query = build_fts_query(
        stripped,
        require_all=require_all,
        strip_stopwords=strip_stopwords,
    )
    if fts_query is None:
        return KeywordSearchResult(hits=(), total_count=0, limit=limit, offset=offset)

    # Combine filename/metadata hits (files_fts) and chunk hits (chunks_fts) per file.
    combined_sql = f"""
        WITH
        file_matches AS (
            SELECT
                rowid AS file_id,
                -bm25(files_fts, 3.0, 1.0, 0.5, 0.5) AS f_score
            FROM files_fts
            WHERE files_fts MATCH ?
        ),
        chunk_raw AS (
            SELECT
                CAST(file_id AS INTEGER) AS file_id,
                -bm25(chunks_fts) AS c_score,
                snippet(chunks_fts, 1, '[', ']', '...', 16) AS excerpt
            FROM chunks_fts
            WHERE chunks_fts MATCH ?
        ),
        chunk_ranked AS (
            SELECT
                file_id,
                c_score,
                excerpt,
                ROW_NUMBER() OVER (
                    PARTITION BY file_id
                    ORDER BY c_score DESC
                ) AS rn
            FROM chunk_raw
        ),
        chunk_best AS (
            SELECT file_id, c_score, excerpt
            FROM chunk_ranked
            WHERE rn = 1
        ),
        merged AS (
            SELECT
                f.id AS file_id,
                f.path AS path,
                f.name AS name,
                f.extension AS extension,
                COALESCE(f.category, 'other') AS category,
                f.size AS size,
                f.modified_at AS modified_at,
                (COALESCE(fm.f_score, 0.0) + COALESCE(cb.c_score, 0.0)) AS score,
                cb.excerpt AS snippet,
                CASE
                    WHEN fm.file_id IS NOT NULL AND cb.file_id IS NOT NULL THEN 'both'
                    WHEN fm.file_id IS NOT NULL THEN 'filename'
                    ELSE 'content'
                END AS matched_in
            FROM files f
            LEFT JOIN file_matches fm ON fm.file_id = f.id
            LEFT JOIN chunk_best cb ON cb.file_id = f.id
            WHERE (fm.file_id IS NOT NULL OR cb.file_id IS NOT NULL)
              AND {where_sql}
        )
    """

    all_params: list[object] = [fts_query, fts_query, *filter_params]
    total_row = conn.execute(
        f"{combined_sql} SELECT COUNT(*) AS cnt FROM merged",
        all_params,
    ).fetchone()
    total_count = int(total_row["cnt"])

    rows = conn.execute(
        f"""
        {combined_sql}
        SELECT file_id, path, name, extension, category, size, modified_at,
               score, snippet, matched_in
        FROM merged
        ORDER BY score DESC, path ASC
        LIMIT ? OFFSET ?
        """,
        [*all_params, limit, offset],
    ).fetchall()

    hits = tuple(
        KeywordSearchHit(
            file_id=int(r["file_id"]),
            path=Path(str(r["path"])),
            name=str(r["name"]),
            extension=str(r["extension"]),
            category=str(r["category"]),
            size_bytes=int(r["size"]),
            modified_at=str(r["modified_at"]),
            score=round(float(r["score"]), 4),
            snippet=str(r["snippet"]) if r["snippet"] is not None else None,
            matched_in=str(r["matched_in"]),
        )
        for r in rows
    )
    return KeywordSearchResult(hits=hits, total_count=total_count, limit=limit, offset=offset)
