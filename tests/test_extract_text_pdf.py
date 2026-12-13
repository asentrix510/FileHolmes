"""Unit tests for PlainTextExtractor and PdfExtractor."""

from __future__ import annotations

from pathlib import Path

import pymupdf

from fileholmes.extract import PdfExtractor, PlainTextExtractor


def test_plain_text_extractor_handles_utf8_cp1252_binary_and_size_limit(tmp_path: Path) -> None:
    extractor = PlainTextExtractor(max_file_bytes=50)

    py_file = tmp_path / "hello.py"
    py_file.write_text("def greet():\n    return 'hi'\n", encoding="utf-8")
    res_py = extractor.extract(py_file)
    assert res_py.status == "extracted"
    assert "def greet" in res_py.text

    legacy_file = tmp_path / "legacy.txt"
    legacy_file.write_bytes("Café résumé".encode("cp1252"))
    res_legacy = extractor.extract(legacy_file)
    assert res_legacy.status == "extracted"
    assert "Café" in res_legacy.text

    empty_file = tmp_path / "empty.txt"
    empty_file.write_text("   \n", encoding="utf-8")
    assert extractor.extract(empty_file).status == "empty"

    binary_disguised = tmp_path / "fake.txt"
    binary_disguised.write_bytes(b"\x00\x01\x02binary")
    assert extractor.extract(binary_disguised).status == "unsupported"

    too_big = tmp_path / "huge.log"
    too_big.write_text("x" * 100, encoding="utf-8")
    assert extractor.extract(too_big).status == "failed"


def test_pdf_extractor_handles_text_scanned_and_corrupted_pdfs(tmp_path: Path) -> None:
    extractor = PdfExtractor()

    # 1. Valid PDF with real text layer
    text_pdf = tmp_path / "notes.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Operating Systems CPU Scheduling Notes")
    doc.save(text_pdf)
    doc.close()

    res_text = extractor.extract(text_pdf)
    assert res_text.status == "extracted"
    assert res_text.page_count == 1
    assert "CPU Scheduling" in res_text.text

    # 2. Scanned / image-only PDF (page with no text layer -> needs_ocr)
    scanned_pdf = tmp_path / "scanned.pdf"
    doc2 = pymupdf.open()
    doc2.new_page()
    doc2.save(scanned_pdf)
    doc2.close()

    res_scan = extractor.extract(scanned_pdf)
    assert res_scan.status == "needs_ocr"
    assert res_scan.page_count == 1

    # 3. Corrupted PDF bytes -> failed gracefully
    bad_pdf = tmp_path / "corrupt.pdf"
    bad_pdf.write_bytes(b"not a real pdf at all")
    res_bad = extractor.extract(bad_pdf)
    assert res_bad.status == "failed"
    assert res_bad.error_message is not None
