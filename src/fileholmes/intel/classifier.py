"""Rule-based file category classification by extension."""

from __future__ import annotations

from typing import Literal

FileCategory = Literal[
    "document",
    "image",
    "video",
    "audio",
    "archive",
    "code",
    "installer",
    "other",
]

_CATEGORY_EXTENSIONS: dict[FileCategory, tuple[str, ...]] = {
    "document": (
        ".pdf",
        ".doc",
        ".docx",
        ".txt",
        ".md",
        ".markdown",
        ".rtf",
        ".odt",
        ".csv",
        ".xls",
        ".xlsx",
        ".ppt",
        ".pptx",
        ".epub",
    ),
    "image": (
        ".jpg",
        ".jpeg",
        ".png",
        ".gif",
        ".bmp",
        ".webp",
        ".svg",
        ".ico",
        ".heic",
        ".tiff",
    ),
    "video": (".mp4", ".mkv", ".avi", ".mov", ".wmv", ".webm", ".flv"),
    "audio": (".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".wma"),
    "archive": (".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".iso"),
    "code": (
        ".py",
        ".js",
        ".ts",
        ".tsx",
        ".jsx",
        ".c",
        ".cpp",
        ".h",
        ".hpp",
        ".cs",
        ".java",
        ".go",
        ".rs",
        ".rb",
        ".php",
        ".html",
        ".css",
        ".scss",
        ".sql",
        ".sh",
        ".ps1",
        ".json",
        ".yaml",
        ".yml",
        ".toml",
        ".xml",
        ".ini",
    ),
    "installer": (".exe", ".msi", ".msix", ".bat", ".cmd", ".dmg", ".deb", ".rpm"),
}

_EXTENSION_LOOKUP: dict[str, FileCategory] = {
    ext: category
    for category, extensions in _CATEGORY_EXTENSIONS.items()
    for ext in extensions
}


def classify_extension(extension: str) -> FileCategory:
    """Return a deterministic file category for a given extension (e.g. `.pdf` or `pdf`)."""
    cleaned = extension.strip().lower()
    if not cleaned:
        return "other"
    if not cleaned.startswith("."):
        cleaned = f".{cleaned}"
    return _EXTENSION_LOOKUP.get(cleaned, "other")
