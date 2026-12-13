"""Filesystem discovery, traversal, and metadata extraction modules."""

from fileholmes.scanner.drives import DriveInfo, discover_drives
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
    "ScanError",
    "ScanEvent",
    "discover_drives",
    "walk_roots",
]
