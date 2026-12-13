"""Unit tests for overlapping boundary-aware text chunking."""

from __future__ import annotations

import pytest

from fileholmes.extract import chunk_text


def test_chunk_text_empty_and_short_inputs() -> None:
    assert chunk_text("   \n\n  ") == []

    short = chunk_text("Hello world", max_chars=100, overlap_chars=20)
    assert len(short) == 1
    assert short[0].chunk_index == 0
    assert short[0].content == "Hello world"
    assert short[0].token_count >= 1


def test_chunk_text_splits_on_boundaries_with_overlap() -> None:
    text = (
        "Paragraph one explains virtual memory paging in operating systems. "
        "It maps virtual addresses to physical frames.\n\n"
        "Paragraph two explains CPU scheduling algorithms like round robin and shortest job first."
    )
    chunks = chunk_text(text, max_chars=110, overlap_chars=25)

    assert len(chunks) >= 2
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    assert all(len(c.content) <= 110 for c in chunks)
    # Every key phrase appears intact across the chunked output.
    joined = " ".join(c.content for c in chunks)
    assert "virtual memory" in joined
    assert "CPU scheduling" in joined


def test_chunk_text_handles_unbroken_strings_without_hanging() -> None:
    unbroken = "A" * 250
    chunks = chunk_text(unbroken, max_chars=100, overlap_chars=20)

    assert len(chunks) >= 3
    assert all(len(c.content) <= 100 for c in chunks)


def test_chunk_text_validates_bounds() -> None:
    with pytest.raises(ValueError):
        chunk_text("hi", max_chars=0)
    with pytest.raises(ValueError):
        chunk_text("hi", max_chars=50, overlap_chars=50)
