"""File intelligence modules: classification, hashing, duplicates, analytics."""

from fileholmes.intel.analytics import (
    CategoryBreakdown,
    ExtensionBreakdown,
    FileStatItem,
    FolderBreakdown,
    StorageSummary,
    get_storage_summary,
)
from fileholmes.intel.classifier import FileCategory, classify_extension
from fileholmes.intel.duplicates import DuplicateFile, DuplicateGroup, find_duplicates
from fileholmes.intel.grouping import (
    FileGroup,
    GroupedFile,
    GroupingSummary,
    GroupType,
    build_file_groups,
)
from fileholmes.intel.hasher import compute_sha256
from fileholmes.intel.projects import DetectedProject, detect_projects

__all__ = [
    "CategoryBreakdown",
    "DetectedProject",
    "DuplicateFile",
    "DuplicateGroup",
    "ExtensionBreakdown",
    "FileCategory",
    "FileGroup",
    "FileStatItem",
    "FolderBreakdown",
    "GroupType",
    "GroupedFile",
    "GroupingSummary",
    "StorageSummary",
    "build_file_groups",
    "classify_extension",
    "compute_sha256",
    "detect_projects",
    "find_duplicates",
    "get_storage_summary",
]
