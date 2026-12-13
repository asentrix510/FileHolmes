"""Document text extraction and chunking modules."""

from fileholmes.extract.base import (
    BaseExtractor,
    ExtractionResult,
    ExtractionStatus,
    ExtractorRegistry,
)
from fileholmes.extract.office_extractors import (
    DocxExtractor,
    PptxExtractor,
    XlsxExtractor,
)
from fileholmes.extract.pdf_extractor import PdfExtractor
from fileholmes.extract.text_extractor import PlainTextExtractor


def create_default_registry() -> ExtractorRegistry:
    """Create an `ExtractorRegistry` pre-populated with all built-in extractors."""
    return ExtractorRegistry(
        (
            PlainTextExtractor(),
            PdfExtractor(),
            DocxExtractor(),
            XlsxExtractor(),
            PptxExtractor(),
        )
    )


__all__ = [
    "BaseExtractor",
    "DocxExtractor",
    "ExtractionResult",
    "ExtractionStatus",
    "ExtractorRegistry",
    "PdfExtractor",
    "PlainTextExtractor",
    "PptxExtractor",
    "XlsxExtractor",
    "create_default_registry",
]
