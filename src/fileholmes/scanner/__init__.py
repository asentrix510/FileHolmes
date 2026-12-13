"""Filesystem discovery, traversal, and metadata extraction modules."""

from fileholmes.scanner.drives import DriveInfo, discover_drives
from fileholmes.scanner.metadata import FileMetadata, extract_metadata, guess_mime_type
from fileholmes.scanner.walker import (
    DiscoveredFile,
    DiscoveredFolder,
    ScanError,
    ScanEvent,
    walk_roots,
)

__all__ = [
    "DiscoveredFile",
    "DiscoveredFolder",
    "DriveInfo",
    "FileMetadata",
    "ScanError",
    "ScanEvent",
    "discover_drives",
    "extract_metadata",
    "guess_mime_type",
    "walk_roots",
]
