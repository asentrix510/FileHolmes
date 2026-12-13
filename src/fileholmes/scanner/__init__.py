"""Filesystem discovery, traversal, and metadata extraction modules."""

from fileholmes.scanner.drives import DriveInfo, discover_drives
from fileholmes.scanner.metadata import FileMetadata, extract_metadata, guess_mime_type
from fileholmes.scanner.pipeline import ScanProgress, ScanSummary, scan_and_index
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
    "ScanProgress",
    "ScanSummary",
    "discover_drives",
    "extract_metadata",
    "guess_mime_type",
    "scan_and_index",
    "walk_roots",
]
