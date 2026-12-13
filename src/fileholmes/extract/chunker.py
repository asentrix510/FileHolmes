"""Overlapping, boundary-aware text chunking for search and RAG retrieval."""

from __future__ import annotations

import re
from dataclasses import dataclass

_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")


@dataclass(frozen=True, slots=True)
class TextChunk:
    """A single chunk sliced from an extracted document."""

    chunk_index: int
    content: str
    token_count: int


def estimate_token_count(text: str) -> int:
    """Approximate token count (~4 characters per token for English/code)."""
    stripped = text.strip()
    if not stripped:
        return 0
    return max(1, (len(stripped) + 3) // 4)


def _find_clean_split(text: str, start: int, max_end: int) -> int:
    """Pick a natural boundary (paragraph, line, sentence, or space) near `max_end`."""
    search_from = start + (max_end - start) // 2
    window = text[search_from:max_end]

    for separator in ("\n\n", "\n", ". ", " "):
        pos = window.rfind(separator)
        if pos != -1:
            split_at = search_from + pos + len(separator)
            if split_at > start:
                return split_at
    return max_end


def chunk_text(
    text: str,
    *,
    max_chars: int = 1000,
    overlap_chars: int = 150,
) -> list[TextChunk]:
    """Split `text` into overlapping chunks while respecting natural boundaries."""
    if max_chars <= 0:
        raise ValueError("max_chars must be positive")
    if overlap_chars < 0 or overlap_chars >= max_chars:
        raise ValueError("overlap_chars must be >= 0 and < max_chars")

    normalized = _MULTI_NEWLINE_RE.sub("\n\n", text.strip())
    if not normalized:
        return []

    chunks: list[TextChunk] = []
    n = len(normalized)
    start = 0
    chunk_index = 0

    while start < n:
        if start + max_chars >= n:
            piece = normalized[start:].strip()
            if piece:
                chunks.append(
                    TextChunk(
                        chunk_index=chunk_index,
                        content=piece,
                        token_count=estimate_token_count(piece),
                    )
                )
            break

        end = _find_clean_split(normalized, start, start + max_chars)
        piece = normalized[start:end].strip()
        if piece:
            chunks.append(
                TextChunk(
                    chunk_index=chunk_index,
                    content=piece,
                    token_count=estimate_token_count(piece),
                )
            )
            chunk_index += 1

        # Guarantee forward progress even on long unbroken strings.
        next_start = max(start + 1, end - overlap_chars)
        if next_start < n and overlap_chars > 0:
            space_pos = normalized.find(" ", next_start, end)
            if space_pos != -1 and space_pos + 1 > start:
                next_start = space_pos + 1
        start = next_start

    return chunks
