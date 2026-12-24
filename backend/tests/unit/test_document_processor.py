"""Extraction from every supported layout, using the built-in samples."""

import io

import pytest
from docx import Document
from PIL import Image

from backend.core.config import settings
from backend.core.types import ScanType
from backend.samples import sample_path
from backend.services.document_processor import DocumentProcessor, UnreadableDocumentError


def extract(name: str):
    return DocumentProcessor().extract_text(sample_path(name).read_bytes(), name)


def test_typed_pdf():
    result = extract("employee-form.pdf")
    assert result.scan_type == ScanType.TEXT
    assert "MH0220190000123" in result.text


def test_word_tables_and_headers_are_read():
    result = extract("vendor-table.docx")
    assert result.scan_type == ScanType.TEXT
    assert "9999 0000 3331" in result.text
    assert "ZZZPS5678Z" in result.text


def test_scanned_page_after_a_typed_page_is_read():
    result = extract("mixed-scan.pdf")
    assert result.scan_type == ScanType.MIXED
    assert result.page_count == 2
    assert "9999 0000 2229" in result.text


def test_picture_is_read():
    assert "9999 0000 2229" in extract("scanned-id.png").text


def test_picture_inside_word_file_is_read():
    document = Document()
    document.add_paragraph("See attached proof")
    document.add_picture(str(sample_path("scanned-id.png")))
    buffer = io.BytesIO()
    document.save(buffer)
    result = DocumentProcessor().extract_text(buffer.getvalue(), "proof.docx")
    assert "9999 0000 2229" in result.text
    assert result.scan_type == ScanType.MIXED


def test_blank_picture_is_rejected():
    buffer = io.BytesIO()
    Image.new("RGB", (400, 400), "white").save(buffer, "PNG")
    with pytest.raises(UnreadableDocumentError, match="No readable text"):
        DocumentProcessor().extract_text(buffer.getvalue(), "blank.png")


def test_damaged_pdf_is_rejected():
    with pytest.raises(UnreadableDocumentError):
        DocumentProcessor().extract_text(b"%PDF-1.4 broken", "broken.pdf")


def test_page_limit(monkeypatch):
    monkeypatch.setattr(settings, "MAX_PDF_PAGES", 1)
    with pytest.raises(UnreadableDocumentError, match="more than 1"):
        extract("mixed-scan.pdf")
