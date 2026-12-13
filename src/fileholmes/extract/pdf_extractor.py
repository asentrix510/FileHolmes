"""PDF text extractor using PyMuPDF with scanned-PDF (`needs_ocr`) detection."""

from __future__ import annotations

from pathlib import Path

import pymupdf

from fileholmes.extract.base import BaseExtractor, ExtractionResult


class PdfExtractor(BaseExtractor):
    """Extracts embedded text from PDF files without executing scripts."""

    supported_extensions = frozenset({".pdf"})

    def extract(self, path: Path) -> ExtractionResult:
        try:
            with pymupdf.open(path) as doc:
                if doc.needs_pass:
                    return ExtractionResult(
                        status="failed",
                        error_message="PDF is password-protected",
                        page_count=len(doc),
                    )
                page_count = len(doc)
                if page_count == 0:
                    return ExtractionResult(status="empty", text="", page_count=0)

                pages_text = [page.get_text("text") for page in doc]
                joined = "\n".join(pages_text).strip()
                if not joined:
                    return ExtractionResult(
                        status="needs_ocr",
                        text="",
                        page_count=page_count,
                    )
                return ExtractionResult(
                    status="extracted",
                    text=joined,
                    page_count=page_count,
                )
        except Exception as exc:
            return ExtractionResult(status="failed", error_message=str(exc))
