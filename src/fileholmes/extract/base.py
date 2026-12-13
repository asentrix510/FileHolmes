"""Base extractor contract, status types, and extension registry."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

ExtractionStatus = Literal["extracted", "needs_ocr", "unsupported", "failed", "empty"]


@dataclass(frozen=True, slots=True)
class ExtractionResult:
    """Normalized output returned by every document extractor."""

    status: ExtractionStatus
    text: str = ""
    error_message: str | None = None
    page_count: int | None = None


class BaseExtractor(ABC):
    """Strategy interface implemented by each format-specific document parser."""

    supported_extensions: frozenset[str] = frozenset()

    def supports(self, path: Path) -> bool:
        """Return True if this extractor handles `path`'s extension."""
        return path.suffix.lower() in self.supported_extensions

    @abstractmethod
    def extract(self, path: Path) -> ExtractionResult:
        """Extract plain text from `path` without executing embedded scripts/macros."""


class ExtractorRegistry:
    """Routes a file path to the matching extractor or returns `unsupported`."""

    def __init__(self, extractors: tuple[BaseExtractor, ...] = ()) -> None:
        self._by_ext: dict[str, BaseExtractor] = {}
        for extractor in extractors:
            self.register(extractor)

    def register(self, extractor: BaseExtractor) -> None:
        """Register an extractor for all of its declared lowercase extensions."""
        for ext in extractor.supported_extensions:
            self._by_ext[ext.lower()] = extractor

    def get_extractor(self, path: Path) -> BaseExtractor | None:
        """Return the registered extractor for `path`, or None if unsupported."""
        return self._by_ext.get(path.suffix.lower())

    def extract(self, path: Path) -> ExtractionResult:
        """Dispatch extraction safely, returning `unsupported` for unknown formats."""
        extractor = self.get_extractor(path)
        if extractor is None:
            return ExtractionResult(status="unsupported")
        return extractor.extract(path)
