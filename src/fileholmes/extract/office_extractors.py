"""Extractors for Microsoft Office formats (DOCX, XLSX, PPTX)."""

from __future__ import annotations

from pathlib import Path

import docx
import openpyxl
import pptx

from fileholmes.extract.base import BaseExtractor, ExtractionResult


class DocxExtractor(BaseExtractor):
    """Extracts paragraphs and tables from Word `.docx` documents."""

    supported_extensions = frozenset({".docx"})

    def extract(self, path: Path) -> ExtractionResult:
        try:
            document = docx.Document(str(path))
            parts: list[str] = [
                p.text.strip() for p in document.paragraphs if p.text and p.text.strip()
            ]
            for table in document.tables:
                for row in table.rows:
                    cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                    if cells:
                        parts.append(" | ".join(cells))

            joined = "\n".join(parts).strip()
            if not joined:
                return ExtractionResult(status="empty", text="")
            return ExtractionResult(status="extracted", text=joined)
        except Exception as exc:
            return ExtractionResult(status="failed", error_message=str(exc))


class XlsxExtractor(BaseExtractor):
    """Extracts sheet names and cell values from Excel `.xlsx` workbooks."""

    supported_extensions = frozenset({".xlsx"})

    def extract(self, path: Path) -> ExtractionResult:
        workbook = None
        try:
            workbook = openpyxl.load_workbook(filename=path, read_only=True, data_only=True)
            sections: list[str] = []
            for sheet_name in workbook.sheetnames:
                sheet = workbook[sheet_name]
                rows_text: list[str] = []
                for row in sheet.iter_rows(values_only=True):
                    cells = [str(cell).strip() for cell in row if cell is not None]
                    non_empty = [c for c in cells if c]
                    if non_empty:
                        rows_text.append(" | ".join(non_empty))
                if rows_text:
                    sections.append(f"[Sheet: {sheet_name}]\n" + "\n".join(rows_text))

            joined = "\n\n".join(sections).strip()
            if not joined:
                return ExtractionResult(status="empty", text="")
            return ExtractionResult(status="extracted", text=joined)
        except Exception as exc:
            return ExtractionResult(status="failed", error_message=str(exc))
        finally:
            if workbook is not None:
                workbook.close()


class PptxExtractor(BaseExtractor):
    """Extracts slide text frames and tables from PowerPoint `.pptx` decks."""

    supported_extensions = frozenset({".pptx"})

    def extract(self, path: Path) -> ExtractionResult:
        try:
            presentation = pptx.Presentation(str(path))
            slides_text: list[str] = []
            for idx, slide in enumerate(presentation.slides, start=1):
                parts: list[str] = []
                for shape in slide.shapes:
                    if shape.has_text_frame:
                        text = shape.text_frame.text.strip()
                        if text:
                            parts.append(text)
                    if shape.has_table:
                        for row in shape.table.rows:
                            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                            if cells:
                                parts.append(" | ".join(cells))
                if parts:
                    slides_text.append(f"[Slide {idx}]\n" + "\n".join(parts))

            joined = "\n\n".join(slides_text).strip()
            if not joined:
                return ExtractionResult(
                    status="empty", text="", page_count=len(presentation.slides)
                )
            return ExtractionResult(
                status="extracted",
                text=joined,
                page_count=len(presentation.slides),
            )
        except Exception as exc:
            return ExtractionResult(status="failed", error_message=str(exc))
