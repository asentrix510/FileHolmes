"""Plain-text and source-code extractor with encoding fallback and binary safety."""

from __future__ import annotations

from pathlib import Path

from fileholmes.extract.base import BaseExtractor, ExtractionResult

DEFAULT_MAX_TEXT_BYTES = 10 * 1024 * 1024  # 10 MiB

_TEXT_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".txt",
        ".md",
        ".markdown",
        ".csv",
        ".log",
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
    }
)

_ENCODINGS: tuple[str, ...] = ("utf-8-sig", "utf-8", "utf-16", "cp1252", "latin-1")


def _looks_binary(sample: bytes) -> bool:
    """Detect NUL bytes in non-UTF-16 files to avoid indexing binary blobs disguised as text."""
    if sample.startswith((b"\xff\xfe", b"\xfe\xff")):
        return False
    return b"\x00" in sample


def _decode_bytes(raw: bytes) -> str:
    """Decode bytes trying UTF-8/UTF-16 first and falling back cleanly to Windows/Latin-1."""
    for encoding in _ENCODINGS:
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


class PlainTextExtractor(BaseExtractor):
    """Extracts UTF-8/UTF-16/legacy-encoded plain text and source code."""

    supported_extensions = _TEXT_EXTENSIONS

    def __init__(self, max_file_bytes: int = DEFAULT_MAX_TEXT_BYTES) -> None:
        self._max_file_bytes = max_file_bytes

    def extract(self, path: Path) -> ExtractionResult:
        try:
            size = path.stat().st_size
            if size == 0:
                return ExtractionResult(status="empty", text="")
            if size > self._max_file_bytes:
                return ExtractionResult(
                    status="failed",
                    error_message=f"File exceeds {self._max_file_bytes} byte extraction limit",
                )
            raw = path.read_bytes()
        except OSError as exc:
            return ExtractionResult(status="failed", error_message=str(exc))

        if _looks_binary(raw[:8192]):
            return ExtractionResult(
                status="unsupported",
                error_message="Binary null bytes detected in text file",
            )

        text = _decode_bytes(raw)
        if not text.strip():
            return ExtractionResult(status="empty", text="")
        return ExtractionResult(status="extracted", text=text)
