"""Persistent ChromaDB vector store operations and SHA-256 duplicate protection."""

from pathlib import Path
from typing import Any

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from config.settings import CHROMA_COLLECTION_NAME, CHROMA_PERSIST_DIR, UPLOADS_DIR
from services.embedding_service import create_embedding_model
from services.pdf_service import ProcessedPDF
from utils.file_utils import resolve_upload_path


class VectorStoreError(RuntimeError):
    """Raised when a local ChromaDB operation fails."""


def get_vector_store(
    embedding_function: Embeddings | None = None,
    persist_directory: str = CHROMA_PERSIST_DIR,
    collection_name: str = CHROMA_COLLECTION_NAME,
) -> Chroma:
    """Open or reuse the persistent local ChromaDB collection."""
    Path(persist_directory).mkdir(parents=True, exist_ok=True)
    embeddings = embedding_function or create_embedding_model()

    try:
        return Chroma(
            collection_name=collection_name,
            embedding_function=embeddings,
            persist_directory=persist_directory,
            collection_metadata={"hnsw:space": "cosine"},
        )
    except Exception as exc:
        raise VectorStoreError(
            "Unable to initialize the local ChromaDB vector database."
        ) from exc


def document_exists(vector_store: Chroma, document_hash: str) -> bool:
    """Return True if chunks for the given SHA-256 document hash are already stored."""
    try:
        result = vector_store.get(
            where={"document_hash": document_hash},
            limit=1,
            include=[],
        )
    except Exception as exc:
        raise VectorStoreError(
            "Failed to query ChromaDB for duplicate checks."
        ) from exc

    return bool(result.get("ids"))


def add_processed_pdf(
    vector_store: Chroma,
    processed_pdf: ProcessedPDF,
) -> dict[str, Any]:
    """Store a processed PDF in ChromaDB unless its SHA-256 hash already exists."""
    if document_exists(vector_store, processed_pdf.document_hash):
        return {
            "status": "duplicate",
            "filename": processed_pdf.filename,
            "document_hash": processed_pdf.document_hash,
            "page_count": processed_pdf.page_count,
            "chunk_count": 0,
        }

    ids = [
        f"{processed_pdf.document_hash}:{chunk.metadata['chunk_index']}"
        for chunk in processed_pdf.chunks
    ]
    try:
        vector_store.add_documents(documents=processed_pdf.chunks, ids=ids)
    except Exception as exc:
        raise VectorStoreError(
            f"Failed to store embeddings for '{processed_pdf.filename}' in ChromaDB."
        ) from exc

    return {
        "status": "indexed",
        "filename": processed_pdf.filename,
        "document_hash": processed_pdf.document_hash,
        "page_count": processed_pdf.page_count,
        "chunk_count": len(processed_pdf.chunks),
    }


def get_indexed_documents(vector_store: Chroma) -> list[dict[str, Any]]:
    """Return a summary list of unique PDFs currently stored in ChromaDB."""
    try:
        data = vector_store.get(include=["metadatas"])
    except Exception as exc:
        raise VectorStoreError(
            "Failed to read stored documents from ChromaDB."
        ) from exc

    grouped: dict[str, dict[str, Any]] = {}
    for meta in data.get("metadatas") or []:
        if not meta:
            continue
        doc_hash = str(meta.get("document_hash", ""))
        source = str(meta.get("source", "Unknown.pdf"))
        page = meta.get("page")

        entry = grouped.setdefault(
            doc_hash or source,
            {
                "source": source,
                "document_hash": doc_hash,
                "pages": set(),
                "chunk_count": 0,
            },
        )
        entry["chunk_count"] += 1
        if page is not None:
            entry["pages"].add(int(page))

    results: list[dict[str, Any]] = []
    for entry in grouped.values():
        results.append(
            {
                "source": entry["source"],
                "document_hash": entry["document_hash"],
                "page_count": len(entry["pages"]),
                "chunk_count": entry["chunk_count"],
            }
        )
    return sorted(results, key=lambda item: item["source"].lower())


def _documents_from_get_result(raw: dict[str, Any]) -> list[Document]:
    """Convert a ChromaDB get() payload into ordered LangChain Documents."""
    texts = raw.get("documents") or []
    metadatas = raw.get("metadatas") or []
    docs = [
        Document(page_content=text, metadata=meta or {})
        for text, meta in zip(texts, metadatas, strict=False)
        if text
    ]
    return sorted(
        docs,
        key=lambda d: (
            str(d.metadata.get("source", "")),
            int(d.metadata.get("page", 0)),
            int(d.metadata.get("chunk_index", 0)),
        ),
    )


def get_documents_for_pdf(vector_store: Chroma, source: str) -> list[Document]:
    """Retrieve all stored chunks belonging to a specific uploaded PDF."""
    try:
        raw = vector_store.get(
            where={"source": source},
            include=["documents", "metadatas"],
        )
    except Exception as exc:
        raise VectorStoreError(
            f"Failed to load chunks for '{source}' from ChromaDB."
        ) from exc

    return _documents_from_get_result(raw)


def get_all_documents(vector_store: Chroma) -> list[Document]:
    """Retrieve all stored chunks across all uploaded PDFs."""
    try:
        raw = vector_store.get(include=["documents", "metadatas"])
    except Exception as exc:
        raise VectorStoreError("Failed to load notes from ChromaDB.") from exc

    return _documents_from_get_result(raw)


def delete_pdf(
    vector_store: Chroma,
    source: str,
    uploads_dir: str = UPLOADS_DIR,
) -> dict[str, Any]:
    """Delete one PDF from both physical uploads storage and ChromaDB."""
    target_path = resolve_upload_path(source, uploads_dir=uploads_dir)
    try:
        raw = vector_store.get(where={"source": source}, include=[])
        vector_ids: list[str] = list(raw.get("ids") or [])
    except Exception as exc:
        raise VectorStoreError("Could not delete the PDF. Please try again.") from exc

    file_exists = target_path.exists()
    if not vector_ids and not file_exists:
        raise ValueError("Could not delete the PDF. Please try again.")

    file_backup: bytes | None = None
    if file_exists:
        try:
            file_backup = target_path.read_bytes()
            target_path.unlink()
        except OSError as exc:
            raise VectorStoreError(
                "Could not delete the PDF. Please try again."
            ) from exc

    if vector_ids:
        try:
            vector_store.delete(ids=vector_ids)
        except Exception as exc:
            if file_backup is not None:
                try:
                    target_path.write_bytes(file_backup)
                except OSError:
                    pass
            raise VectorStoreError(
                "Could not delete the PDF. Please try again."
            ) from exc

    return {
        "source": source,
        "deleted_vectors": len(vector_ids),
        "deleted_file": file_exists,
    }


def delete_all_pdfs(
    vector_store: Chroma,
    uploads_dir: str = UPLOADS_DIR,
) -> dict[str, Any]:
    """Delete all uploaded PDFs from physical storage and the notes Chroma collection."""
    try:
        raw = vector_store.get(include=[])
        all_ids: list[str] = list(raw.get("ids") or [])
    except Exception as exc:
        raise VectorStoreError("Could not delete all PDFs. Please try again.") from exc

    folder = Path(uploads_dir)
    pdf_paths = (
        [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"]
        if folder.exists()
        else []
    )

    if not all_ids and not pdf_paths:
        return {"deleted_vectors": 0, "deleted_files": 0}

    backups: list[tuple[Path, bytes]] = []
    try:
        for path in pdf_paths:
            backups.append((path, path.read_bytes()))
        for path in pdf_paths:
            path.unlink()
    except OSError as exc:
        for path, content in backups:
            if not path.exists():
                try:
                    path.write_bytes(content)
                except OSError:
                    pass
        raise VectorStoreError("Could not delete all PDFs. Please try again.") from exc

    if all_ids:
        try:
            vector_store.delete(ids=all_ids)
        except Exception as exc:
            for path, content in backups:
                try:
                    path.write_bytes(content)
                except OSError:
                    pass
            raise VectorStoreError(
                "Could not delete all PDFs. Please try again."
            ) from exc

    return {
        "deleted_vectors": len(all_ids),
        "deleted_files": len(pdf_paths),
    }
