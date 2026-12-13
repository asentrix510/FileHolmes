"""Unit tests for deterministic rule-based file extension classification."""

from __future__ import annotations

import pytest

from fileholmes.intel import classify_extension


@pytest.mark.parametrize(
    ("extension", "expected"),
    [
        (".pdf", "document"),
        (".DOCX", "document"),
        ("md", "document"),
        (".jpg", "image"),
        (".PNG", "image"),
        (".mp4", "video"),
        (".mp3", "audio"),
        (".zip", "archive"),
        (".py", "code"),
        (".TSX", "code"),
        (".exe", "installer"),
        (".unknown123", "other"),
        ("", "other"),
        ("   ", "other"),
    ],
)
def test_classify_extension_maps_known_and_unknown_extensions(
    extension: str, expected: str
) -> None:
    assert classify_extension(extension) == expected
