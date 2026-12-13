"""Document text extraction and chunking modules."""

from fileholmes.extract.base import (
    BaseExtractor,
    ExtractionResult,
    ExtractionStatus,
    ExtractorRegistry,
)
from fileholmes.extract.chunker import TextChunk, chunk_text, estimate_token_count
from fileholmes.extract.office_extractors import (
    DocxExtractor,
    PptxExtractor,
    XlsxExtractor,
)
from fileholmes.extract.pdf_extractor import PdfExtractor
from fileholmes.extract.pipeline import IngestionSummary, ingest_documents
from fileholmes.extract.registry import create_default_registry
from fileholmes.extract.text_extractor import PlainTextExtractor

__all__ = [
    "BaseExtractor",
    "DocxExtractor",
    "ExtractionResult",
    "ExtractionStatus",
    "ExtractorRegistry",
    "IngestionSummary",
    "PdfExtractor",
    "PlainTextExtractor",
    "PptxExtractor",
    "TextChunk",
    "XlsxExtractor",
    "chunk_text",
    "create_default_registry",
    "estimate_token_count",
    "ingest_documents",
]
