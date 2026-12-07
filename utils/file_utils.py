"""File validation and hashing utilities for uploaded PDFs."""

import hashlib
from collections.abc import Sequence
from typing import Any

from config.settings import MAX_PDF_SIZE_MB, MAX_UPLOAD_FILES


def compute_sha256(file_bytes: bytes) -> str:
    """Return the lowercase SHA-256 hex digest of raw file bytes."""
    return hashlib.sha256(file_bytes).hexdigest()


def validate_pdf_file(
    filename: str,
    file_bytes: bytes,
    max_size_mb: int = MAX_PDF_SIZE_MB,
) -> None:
    """Validate that an uploaded file is a non-empty, size-compliant PDF."""
    if not filename or not filename.lower().endswith(".pdf"):
        raise ValueError(
            f"Invalid file '{filename}'. Only PDF files (.pdf) are allowed."
        )

    if not file_bytes:
        raise ValueError(f"The file '{filename}' is empty.")

    max_bytes = max_size_mb * 1024 * 1024
    if len(file_bytes) > max_bytes:
        raise ValueError(
            f"The file '{filename}' exceeds the {max_size_mb} MB size limit."
        )

    if not file_bytes.lstrip().startswith(b"%PDF-"):
        raise ValueError(
            f"The file '{filename}' does not appear to be a valid PDF document."
        )


def validate_upload_batch(
    files: Sequence[Any],
    max_files: int = MAX_UPLOAD_FILES,
) -> None:
    """Ensure the student selected between 1 and max_files files per upload."""
    if not files:
        raise ValueError("Please upload at least one PDF file.")
    if len(files) > max_files:
        raise ValueError(f"You can upload a maximum of {max_files} PDFs at a time.")
