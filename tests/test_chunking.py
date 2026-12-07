"""Tests for text cleaning and metadata-preserving chunking."""

from services.pdf_service import chunk_pdf_pages
from utils.text_utils import clean_text, sanitize_question


def test_clean_text_collapses_extra_whitespace() -> None:
    """Ensure excessive spaces and blank lines are normalized."""
    raw = "Line   one\r\n\r\n\r\nLine\t\ttwo   \r\n"
    assert clean_text(raw) == "Line one\n\nLine two"


def test_chunk_pdf_pages_preserves_metadata_and_limits() -> None:
    """Verify chunk size limits, 1-indexed page numbers, and sequential chunk_index."""
    long_page_one = " ".join(["stack"] * 300)
    long_page_two = " ".join(["queue"] * 120)
    pages = [(1, long_page_one), (2, long_page_two)]

    chunks = chunk_pdf_pages(
        filename="Data_Structures.pdf",
        document_hash="abc123",
        pages=pages,
        chunk_size=800,
        chunk_overlap=100,
    )

    assert len(chunks) >= 3
    for expected_idx, chunk in enumerate(chunks):
        assert len(chunk.page_content) <= 800
        assert chunk.metadata["source"] == "Data_Structures.pdf"
        assert chunk.metadata["document_hash"] == "abc123"
        assert chunk.metadata["chunk_index"] == expected_idx
        assert chunk.metadata["page"] in {1, 2}

    assert chunks[0].metadata["page"] == 1
    assert chunks[-1].metadata["page"] == 2


def test_sanitize_question_rejects_empty_input() -> None:
    """Verify blank questions raise a user-friendly ValueError."""
    assert sanitize_question("  What is a stack?  ") == "What is a stack?"
    try:
        sanitize_question("   \n\t  ")
    except ValueError as exc:
        assert "Please enter a question" in str(exc)
    else:
        raise AssertionError("Expected ValueError for blank question.")
