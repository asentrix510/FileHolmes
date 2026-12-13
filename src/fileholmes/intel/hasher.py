"""Streaming cryptographic SHA-256 hashing with bounded memory usage."""

from __future__ import annotations

import hashlib
from pathlib import Path

DEFAULT_CHUNK_SIZE = 1024 * 1024  # 1 MiB


def compute_sha256(path: Path, chunk_size: int = DEFAULT_CHUNK_SIZE) -> str:
    """Compute hex SHA-256 digest of `path` using fixed-size streaming reads.

    Reading in chunks keeps RAM usage constant (O(chunk_size)) even for multi-GB files.
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")

    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            hasher.update(chunk)
    return hasher.hexdigest()
