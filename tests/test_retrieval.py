"""Tests for ChromaDB persistence, SHA-256 duplicate checks, and MMR retrieval."""

import math
from pathlib import Path

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from services.pdf_service import ProcessedPDF
from services.retrieval_service import retrieve_relevant_chunks
from services.vector_store import (
    add_processed_pdf,
    get_indexed_documents,
    get_vector_store,
)


class _KeywordEmbeddings(Embeddings):
    """Deterministic local embeddings for testing vector search without API calls."""

    _TOPICS = (
        ("stack", "lifo", "push", "pop"),
        ("queue", "fifo", "enqueue", "dequeue"),
        ("linked", "node", "nodes", "pointer", "reference"),
        ("quantum", "qubit", "superposition"),
    )

    def _embed(self, text: str) -> list[float]:
        lowered = text.lower()
        vec = [float(sum(1 for kw in group if kw in lowered)) for group in self._TOPICS]
        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0.0:
            return [0.0, 0.0, 0.0, 0.0]
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


def _sample_processed_pdf(
    filename: str = "Data_Structures.pdf",
    doc_hash: str = "hash_ds_1",
) -> ProcessedPDF:
    chunks = [
        Document(
            page_content="A stack follows the LIFO principle (Last In, First Out).",
            metadata={
                "source": filename,
                "page": 1,
                "document_hash": doc_hash,
                "chunk_index": 0,
            },
        ),
        Document(
            page_content="A queue follows the FIFO principle with enqueue and dequeue.",
            metadata={
                "source": filename,
                "page": 2,
                "document_hash": doc_hash,
                "chunk_index": 1,
            },
        ),
        Document(
            page_content="A linked list has nodes where each node has a pointer to the next node.",
            metadata={
                "source": filename,
                "page": 3,
                "document_hash": doc_hash,
                "chunk_index": 2,
            },
        ),
    ]
    return ProcessedPDF(
        filename=filename,
        document_hash=doc_hash,
        page_count=3,
        chunks=chunks,
    )


def test_duplicate_upload_is_skipped_and_persists_across_reopen(tmp_path: Path) -> None:
    """Verify SHA-256 duplicate protection and local persistence across reloads."""
    persist_dir = str(tmp_path / "chroma")
    embeddings = _KeywordEmbeddings()
    store = get_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
        collection_name="test_notes",
    )

    pdf = _sample_processed_pdf()
    first = add_processed_pdf(store, pdf)
    second = add_processed_pdf(store, pdf)

    assert first["status"] == "indexed"
    assert first["chunk_count"] == 3
    assert second["status"] == "duplicate"
    assert second["chunk_count"] == 0

    reopened = get_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
        collection_name="test_notes",
    )
    indexed = get_indexed_documents(reopened)
    assert len(indexed) == 1
    assert indexed[0]["source"] == "Data_Structures.pdf"
    assert indexed[0]["chunk_count"] == 3


def test_relevant_and_unrelated_retrieval_behavior(tmp_path: Path) -> None:
    """Verify relevant questions return chunks and unrelated questions fail threshold."""
    persist_dir = str(tmp_path / "chroma")
    store = get_vector_store(
        embedding_function=_KeywordEmbeddings(),
        persist_directory=persist_dir,
        collection_name="test_retrieval",
    )
    add_processed_pdf(store, _sample_processed_pdf())

    relevant = retrieve_relevant_chunks(
        vector_store=store,
        query="What principle does a stack follow?",
        k=2,
        fetch_k=3,
        relevance_threshold=0.5,
    )
    assert relevant.is_relevant is True
    assert any("LIFO" in doc.page_content for doc in relevant.documents)

    unrelated = retrieve_relevant_chunks(
        vector_store=store,
        query="What is quantum superposition?",
        k=2,
        fetch_k=3,
        relevance_threshold=0.5,
    )
    assert unrelated.is_relevant is False
    assert unrelated.documents == []


def test_retrieval_filter_by_selected_pdf(tmp_path: Path) -> None:
    """Ensure metadata filtering limits chunks to the selected PDF filename."""
    persist_dir = str(tmp_path / "chroma")
    store = get_vector_store(
        embedding_function=_KeywordEmbeddings(),
        persist_directory=persist_dir,
        collection_name="test_filter",
    )
    add_processed_pdf(store, _sample_processed_pdf("Notes_A.pdf", "hash_a"))
    add_processed_pdf(store, _sample_processed_pdf("Notes_B.pdf", "hash_b"))

    filtered = retrieve_relevant_chunks(
        vector_store=store,
        query="Explain linked list nodes and pointer",
        k=2,
        fetch_k=4,
        selected_source="Notes_B.pdf",
        relevance_threshold=0.5,
    )
    assert filtered.is_relevant is True
    assert all(doc.metadata["source"] == "Notes_B.pdf" for doc in filtered.documents)
