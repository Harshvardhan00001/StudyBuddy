"""PDF text extraction, cleaning, and metadata-preserving chunking service."""

import io
from dataclasses import dataclass

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from config.settings import CHUNK_OVERLAP, CHUNK_SIZE
from utils.file_utils import compute_sha256, validate_pdf_file
from utils.text_utils import clean_text


@dataclass(frozen=True)
class ProcessedPDF:
    """Result of extracting and chunking a single uploaded PDF."""

    filename: str
    document_hash: str
    page_count: int
    chunks: list[Document]


def extract_pages_from_pdf(
    filename: str, file_bytes: bytes
) -> tuple[int, list[tuple[int, str]]]:
    """Extract cleaned, 1-indexed page texts from PDF bytes."""
    validate_pdf_file(filename, file_bytes)

    try:
        reader = PdfReader(io.BytesIO(file_bytes))
    except (PdfReadError, OSError, ValueError) as exc:
        raise ValueError(
            f"Could not read '{filename}'. The PDF may be corrupted."
        ) from exc

    if reader.is_encrypted:
        raise ValueError(f"'{filename}' is password-protected and cannot be read.")

    page_count = len(reader.pages)
    if page_count == 0:
        raise ValueError(f"'{filename}' contains no pages.")

    extracted_pages: list[tuple[int, str]] = []
    for page_number, page in enumerate(reader.pages, start=1):
        try:
            raw_text = page.extract_text() or ""
        except Exception as exc:
            raise ValueError(
                f"Failed to extract text from page {page_number} of '{filename}'."
            ) from exc

        cleaned = clean_text(raw_text)
        if cleaned:
            extracted_pages.append((page_number, cleaned))

    if not extracted_pages:
        raise ValueError(
            f"No readable text was found in '{filename}'. "
            "Scanned or image-only PDFs are not supported in Study Buddy v1."
        )

    return page_count, extracted_pages


def chunk_pdf_pages(
    filename: str,
    document_hash: str,
    pages: list[tuple[int, str]],
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
) -> list[Document]:
    """Split extracted PDF pages into chunks while preserving source and page metadata."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )

    chunks: list[Document] = []
    chunk_index = 0
    for page_number, page_text in pages:
        for text_chunk in splitter.split_text(page_text):
            chunks.append(
                Document(
                    page_content=text_chunk,
                    metadata={
                        "source": filename,
                        "page": page_number,
                        "document_hash": document_hash,
                        "chunk_index": chunk_index,
                    },
                )
            )
            chunk_index += 1

    return chunks


def process_pdf(filename: str, file_bytes: bytes) -> ProcessedPDF:
    """Validate, hash, extract, clean, and chunk a PDF into LangChain Documents."""
    document_hash = compute_sha256(file_bytes)
    page_count, pages = extract_pages_from_pdf(filename, file_bytes)
    chunks = chunk_pdf_pages(
        filename=filename,
        document_hash=document_hash,
        pages=pages,
    )
    return ProcessedPDF(
        filename=filename,
        document_hash=document_hash,
        page_count=page_count,
        chunks=chunks,
    )
