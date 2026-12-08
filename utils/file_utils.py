"""File validation and hashing utilities for uploaded PDFs."""

import hashlib
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from config.settings import MAX_PDF_SIZE_MB, MAX_UPLOAD_FILES, UPLOADS_DIR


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


def resolve_upload_path(filename: str, uploads_dir: str = UPLOADS_DIR) -> Path:
    """Return a safe path inside uploads_dir for the given filename."""
    safe_name = Path(filename).name.strip()
    if not safe_name or safe_name in {".", ".."}:
        raise ValueError(f"Invalid filename '{filename}'.")
    return Path(uploads_dir) / safe_name


def save_uploaded_pdf(
    filename: str,
    file_bytes: bytes,
    uploads_dir: str = UPLOADS_DIR,
) -> Path:
    """Persist an uploaded PDF file into the local uploads directory."""
    target_path = resolve_upload_path(filename, uploads_dir=uploads_dir)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_bytes(file_bytes)
    return target_path


def delete_uploaded_file(
    filename: str,
    uploads_dir: str = UPLOADS_DIR,
) -> bool:
    """Delete a single PDF from uploads_dir if present; return True if deleted."""
    target_path = resolve_upload_path(filename, uploads_dir=uploads_dir)
    if not target_path.exists():
        return False
    target_path.unlink()
    return True


def delete_all_uploaded_files(uploads_dir: str = UPLOADS_DIR) -> int:
    """Delete all PDF files inside uploads_dir and return the number removed."""
    folder = Path(uploads_dir)
    if not folder.exists():
        return 0

    removed = 0
    for path in list(folder.iterdir()):
        if path.is_file() and path.suffix.lower() == ".pdf":
            path.unlink()
            removed += 1
    return removed
