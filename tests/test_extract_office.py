"""Unit tests for DOCX, XLSX, and PPTX extractors including corrupted inputs."""

from __future__ import annotations

from pathlib import Path

import docx
import openpyxl
import pptx
import pytest

from fileholmes.extract import (
    DocxExtractor,
    PptxExtractor,
    XlsxExtractor,
    create_default_registry,
)


def test_docx_extractor_reads_paragraphs_and_tables(tmp_path: Path) -> None:
    doc_path = tmp_path / "resume.docx"
    document = docx.Document()
    document.add_paragraph("Karsan Developer")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Skill"
    table.cell(0, 1).text = "Python & FastAPI"
    document.save(str(doc_path))

    result = DocxExtractor().extract(doc_path)
    assert result.status == "extracted"
    assert "Karsan Developer" in result.text
    assert "Skill | Python & FastAPI" in result.text


def test_xlsx_extractor_reads_multiple_sheets_and_closes_handle(tmp_path: Path) -> None:
    xlsx_path = tmp_path / "budget.xlsx"
    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "Expenses"
    ws1.append(["Item", "Cost"])
    ws1.append(["Server", 120])
    ws2 = wb.create_sheet("Notes")
    ws2.append(["Reviewed Q1"])
    wb.save(xlsx_path)
    wb.close()

    result = XlsxExtractor().extract(xlsx_path)
    assert result.status == "extracted"
    assert "[Sheet: Expenses]" in result.text
    assert "Server | 120" in result.text
    assert "[Sheet: Notes]" in result.text

    # Confirm workbook handle was closed so Windows allows immediate deletion.
    xlsx_path.unlink()
    assert not xlsx_path.exists()


def test_pptx_extractor_reads_slides_and_tables(tmp_path: Path) -> None:
    pptx_path = tmp_path / "deck.pptx"
    prs = pptx.Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "System Architecture"
    slide.placeholders[1].text = "Local-first RAG pipeline"
    prs.save(str(pptx_path))

    result = PptxExtractor().extract(pptx_path)
    assert result.status == "extracted"
    assert result.page_count == 1
    assert "[Slide 1]" in result.text
    assert "System Architecture" in result.text
    assert "Local-first RAG pipeline" in result.text


@pytest.mark.parametrize("ext", [".docx", ".xlsx", ".pptx"])
def test_office_extractors_handle_corrupted_files_gracefully(tmp_path: Path, ext: str) -> None:
    broken = tmp_path / f"corrupt{ext}"
    broken.write_bytes(b"corrupted-non-zip-bytes")

    registry = create_default_registry()
    result = registry.extract(broken)
    assert result.status == "failed"
    assert result.error_message is not None
