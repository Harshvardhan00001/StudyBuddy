"""Tests for individual and bulk PDF deletion across physical storage, ChromaDB, and UI."""

import math
from pathlib import Path
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from streamlit.testing.v1 import AppTest

from config.settings import NOT_FOUND_MESSAGE
from services.chat_service import answer_question
from services.pdf_service import ProcessedPDF
from services.pyq_service import get_pyq_vector_store, store_pyq_questions
from services.vector_store import (
    VectorStoreError,
    add_processed_pdf,
    delete_all_pdfs,
    delete_pdf,
    get_indexed_documents,
    get_vector_store,
)
from utils.file_utils import resolve_upload_path, save_uploaded_pdf


class _DeleteTestEmbeddings(Embeddings):
    """Deterministic keyword embeddings for testing deletion and RAG isolation."""

    _WORDS = ("discriminant", "quadratic", "newton", "force", "mass")

    def _vec(self, text: str) -> list[float]:
        lowered = text.lower()
        vec = [float(lowered.count(w)) for w in self._WORDS]
        norm = math.sqrt(sum(v * v for v in vec))
        return [v / norm for v in vec] if norm else [0.0] * len(self._WORDS)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


class _StubChatLLM:
    """Stub LLM returning a grounded response."""

    def invoke(self, _messages: list[object]) -> SimpleNamespace:
        return SimpleNamespace(
            content="Discriminant is used in quadratic equations.\nUSED_SOURCES: [1]"
        )


def _seed_pdf(
    notes_store,
    uploads_dir: str,
    filename: str,
    doc_hash: str,
    content: str,
) -> Path:
    """Save a dummy PDF to uploads_dir and index it into notes_store."""
    pdf_bytes = f"%PDF-1.4\n% {filename}\n".encode()
    saved_path = save_uploaded_pdf(filename, pdf_bytes, uploads_dir=uploads_dir)
    add_processed_pdf(
        notes_store,
        ProcessedPDF(
            filename=filename,
            document_hash=doc_hash,
            page_count=1,
            chunks=[
                Document(
                    page_content=content,
                    metadata={
                        "source": filename,
                        "page": 1,
                        "document_hash": doc_hash,
                        "chunk_index": 0,
                    },
                )
            ],
        ),
    )
    return saved_path


def test_save_and_delete_individual_pdf_removes_file_and_vectors_only(
    tmp_path: Path,
) -> None:
    """Delete one PDF from uploads and ChromaDB while preserving other PDFs and PYQs."""
    persist_dir = str(tmp_path / "chroma")
    uploads_dir = str(tmp_path / "uploads")
    embeddings = _DeleteTestEmbeddings()

    notes_store = get_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )
    pyq_store = get_pyq_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )
    store_pyq_questions(
        pyq_store,
        [
            {
                "question": "Solve quadratic equation.",
                "year": 2023,
                "subject": "Maths",
                "chapter": "1",
                "topic": "Quadratic",
                "marks": 5,
                "source_file": "Maths_2023.pdf",
                "document_hash": "pyq_hash",
                "question_index": 0,
            }
        ],
    )

    maths_path = _seed_pdf(
        notes_store,
        uploads_dir,
        "Maths.pdf",
        "hash_maths",
        "Quadratic equations use discriminant.",
    )
    physics_path = _seed_pdf(
        notes_store,
        uploads_dir,
        "Physics.pdf",
        "hash_physics",
        "Newton force equals mass times acceleration.",
    )

    result = delete_pdf(notes_store, "Maths.pdf", uploads_dir=uploads_dir)
    assert result["deleted_file"] is True
    assert result["deleted_vectors"] == 1
    assert not maths_path.exists()
    assert physics_path.exists()

    remaining = get_indexed_documents(notes_store)
    assert [d["source"] for d in remaining] == ["Physics.pdf"]
    assert len(pyq_store.get(include=[])["ids"]) == 1
    assert (Path(persist_dir) / "chroma.sqlite3").exists()


def test_delete_all_pdfs_clears_uploads_and_notes_without_touching_pyqs(
    tmp_path: Path,
) -> None:
    """Delete all uploaded PDFs and note vectors while keeping pyq_questions intact."""
    persist_dir = str(tmp_path / "chroma")
    uploads_dir = str(tmp_path / "uploads")
    embeddings = _DeleteTestEmbeddings()

    notes_store = get_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )
    pyq_store = get_pyq_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )
    store_pyq_questions(
        pyq_store,
        [
            {
                "question": "State Newton's second law.",
                "year": 2022,
                "subject": "Physics",
                "chapter": "2",
                "topic": "Newton",
                "marks": 5,
                "source_file": "Physics_2022.pdf",
                "document_hash": "pyq_phys",
                "question_index": 0,
            }
        ],
    )

    maths_path = _seed_pdf(
        notes_store,
        uploads_dir,
        "Maths.pdf",
        "hash_maths",
        "Quadratic equations use discriminant.",
    )
    physics_path = _seed_pdf(
        notes_store,
        uploads_dir,
        "Physics.pdf",
        "hash_physics",
        "Newton force equals mass times acceleration.",
    )

    result = delete_all_pdfs(notes_store, uploads_dir=uploads_dir)
    assert result["deleted_files"] == 2
    assert result["deleted_vectors"] == 2
    assert not maths_path.exists()
    assert not physics_path.exists()
    assert get_indexed_documents(notes_store) == []
    assert len(pyq_store.get(include=[])["ids"]) == 1
    assert (Path(persist_dir) / "chroma.sqlite3").exists()


def test_delete_pdf_nonexistent_and_failure_rollback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Handle missing PDFs and roll back physical files if ChromaDB deletion fails."""
    persist_dir = str(tmp_path / "chroma")
    uploads_dir = str(tmp_path / "uploads")
    notes_store = get_vector_store(
        embedding_function=_DeleteTestEmbeddings(),
        persist_directory=persist_dir,
    )

    with pytest.raises(ValueError, match="Could not delete the PDF"):
        delete_pdf(notes_store, "Missing.pdf", uploads_dir=uploads_dir)

    maths_path = _seed_pdf(
        notes_store,
        uploads_dir,
        "Maths.pdf",
        "hash_maths",
        "Quadratic equations use discriminant.",
    )

    def _failing_delete(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("Simulated ChromaDB failure")

    monkeypatch.setattr(notes_store, "delete", _failing_delete)
    with pytest.raises(VectorStoreError, match="Could not delete the PDF"):
        delete_pdf(notes_store, "Maths.pdf", uploads_dir=uploads_dir)
    assert maths_path.exists()
    assert [d["source"] for d in get_indexed_documents(notes_store)] == ["Maths.pdf"]

    with pytest.raises(VectorStoreError, match="Could not delete all PDFs"):
        delete_all_pdfs(notes_store, uploads_dir=uploads_dir)
    assert maths_path.exists()
    assert [d["source"] for d in get_indexed_documents(notes_store)] == ["Maths.pdf"]


def test_chatbot_cannot_retrieve_deleted_pdf(tmp_path: Path) -> None:
    """After deleting a PDF, chatbot queries no longer retrieve its content."""
    persist_dir = str(tmp_path / "chroma")
    uploads_dir = str(tmp_path / "uploads")
    notes_store = get_vector_store(
        embedding_function=_DeleteTestEmbeddings(),
        persist_directory=persist_dir,
    )

    _seed_pdf(
        notes_store,
        uploads_dir,
        "Maths.pdf",
        "hash_maths",
        "Quadratic equations use discriminant.",
    )
    _seed_pdf(
        notes_store,
        uploads_dir,
        "Physics.pdf",
        "hash_physics",
        "Newton force equals mass times acceleration.",
    )

    llm = _StubChatLLM()
    before = answer_question("What uses discriminant?", notes_store, llm=llm)
    assert before["found"] is True

    delete_pdf(notes_store, "Maths.pdf", uploads_dir=uploads_dir)

    after = answer_question("What uses discriminant?", notes_store, llm=llm)
    assert after["found"] is False
    assert after["answer"] == NOT_FOUND_MESSAGE


def test_resolve_upload_path_blocks_traversal(tmp_path: Path) -> None:
    """Sanitize path-traversal filenames so uploads stay inside uploads_dir."""
    uploads_dir = str(tmp_path / "uploads")
    resolved = resolve_upload_path("../../Maths.pdf", uploads_dir=uploads_dir)
    assert resolved == Path(uploads_dir) / "Maths.pdf"


def test_streamlit_notes_delete_ui_cancel_confirm_and_delete_all(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test Notes page Delete & Delete All dialogs and chat history preservation."""
    import streamlit as st

    from config import settings
    from services import vector_store as vector_store_mod

    persist_dir = str(tmp_path / "chroma")
    uploads_dir = str(tmp_path / "uploads")
    notes_store = get_vector_store(
        embedding_function=_DeleteTestEmbeddings(),
        persist_directory=persist_dir,
    )
    _seed_pdf(
        notes_store,
        uploads_dir,
        "Maths.pdf",
        "hash_maths",
        "Quadratic equations use discriminant.",
    )
    _seed_pdf(
        notes_store,
        uploads_dir,
        "Physics.pdf",
        "hash_physics",
        "Newton force equals mass times acceleration.",
    )

    st.cache_data.clear()
    st.cache_resource.clear()
    monkeypatch.setattr(settings, "UPLOADS_DIR", uploads_dir)
    monkeypatch.setattr(settings, "is_api_key_configured", lambda: True)
    monkeypatch.setattr(vector_store_mod, "get_vector_store", lambda: notes_store)

    app_path = str(Path(__file__).resolve().parent.parent / "app.py")
    at = AppTest.from_file(app_path).run(timeout=30)
    assert not at.exception
    at.session_state["messages"] = [{"role": "user", "content": "Hello", "sources": []}]
    at.button(key="nav_btn_Notes").click().run(timeout=30)
    assert not at.exception

    # Click Delete next to Maths.pdf -> Cancel leaves both PDFs intact
    at.button(key="delete_pdf_btn_Maths.pdf").click().run(timeout=30)
    assert not at.exception
    at.button(key="cancel_delete_pdf_btn").click().run(timeout=30)
    assert not at.exception
    assert [d["source"] for d in get_indexed_documents(notes_store)] == [
        "Maths.pdf",
        "Physics.pdf",
    ]

    # Click Delete next to Maths.pdf -> Yes, Delete removes Maths.pdf only
    at.button(key="delete_pdf_btn_Maths.pdf").click().run(timeout=30)
    at.button(key="confirm_delete_pdf_btn").click().run(timeout=30)
    assert not at.exception
    assert any("Maths.pdf deleted successfully." in m.value for m in at.success)
    assert [d["source"] for d in get_indexed_documents(notes_store)] == ["Physics.pdf"]
    assert len(at.session_state["messages"]) == 1

    # Click Delete All PDFs -> Yes, Delete All removes remaining PDFs and keeps chat history
    at.button(key="delete_all_pdfs_btn").click().run(timeout=30)
    at.button(key="confirm_delete_all_btn").click().run(timeout=30)
    assert not at.exception
    assert any("All PDFs deleted successfully." in m.value for m in at.success)
    assert any("No PDFs uploaded yet." in c.value for c in at.caption)
    assert get_indexed_documents(notes_store) == []
    assert len(at.session_state["messages"]) == 1
