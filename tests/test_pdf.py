"""Tests for PDF upload validation, hashing, and text extraction."""

from pathlib import Path

import pytest

from services.pdf_service import process_pdf
from utils.file_utils import compute_sha256, validate_pdf_file, validate_upload_batch

SAMPLE_PDF_PATH = Path(__file__).resolve().parent.parent / "notes" / "sample_notes.pdf"


def _build_blank_pdf_bytes() -> bytes:
    """Create a minimal valid PDF with one blank page (no extractable text)."""
    objs = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>"),
        (3, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >>"),
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0] * 4
    for obj_id, body in objs:
        offsets[obj_id] = len(out)
        out.extend(f"{obj_id} 0 obj\n".encode())
        out.extend(body)
        out.extend(b"\nendobj\n")
    xref_pos = len(out)
    out.extend(b"xref\n0 4\n0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode())
    out.extend(
        f"trailer\n<< /Size 4 /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    )
    return bytes(out)


def test_process_sample_pdf_extracts_pages_and_hash() -> None:
    """Verify sample_notes.pdf extracts 3 pages with 1-indexed metadata."""
    pdf_bytes = SAMPLE_PDF_PATH.read_bytes()
    processed = process_pdf("sample_notes.pdf", pdf_bytes)

    assert processed.filename == "sample_notes.pdf"
    assert processed.page_count == 3
    assert processed.document_hash == compute_sha256(pdf_bytes)
    assert len(processed.chunks) >= 3
    pages = {chunk.metadata["page"] for chunk in processed.chunks}
    assert pages == {1, 2, 3}


def test_invalid_file_and_batch_limits_rejected() -> None:
    """Reject non-PDF extensions, empty payloads, and uploads exceeding 3 files."""
    with pytest.raises(ValueError, match="Only PDF files"):
        validate_pdf_file("notes.txt", b"hello")

    with pytest.raises(ValueError, match="empty"):
        validate_pdf_file("empty.pdf", b"")

    with pytest.raises(ValueError, match="valid PDF"):
        validate_pdf_file("fake.pdf", b"not a pdf stream")

    with pytest.raises(ValueError, match="maximum of 3 PDFs"):
        validate_upload_batch(["a.pdf", "b.pdf", "c.pdf", "d.pdf"], max_files=3)


def test_blank_pdf_with_no_text_is_rejected() -> None:
    """Reject PDFs that contain pages with zero extractable text."""
    blank_pdf = _build_blank_pdf_bytes()
    with pytest.raises(ValueError, match="No readable text was found"):
        process_pdf("blank.pdf", blank_pdf)
