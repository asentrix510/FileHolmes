"""File intelligence modules: classification, hashing, duplicates, analytics."""

from fileholmes.intel.classifier import FileCategory, classify_extension
from fileholmes.intel.duplicates import DuplicateFile, DuplicateGroup, find_duplicates
from fileholmes.intel.hasher import compute_sha256

__all__ = [
    "DuplicateFile",
    "DuplicateGroup",
    "FileCategory",
    "classify_extension",
    "compute_sha256",
    "find_duplicates",
]
