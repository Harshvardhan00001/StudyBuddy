"""Tests for grounded RAG chatbot responses, citations, not-found handling, and summaries."""

import json
import math
from pathlib import Path
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from config.settings import NOT_FOUND_MESSAGE
from services.chat_service import ChatServiceError, answer_question
from services.pdf_service import ProcessedPDF
from services.summary_service import SummaryServiceError, summarize_pdf
from services.vector_store import add_processed_pdf, get_vector_store


class _SimpleEmbeddings(Embeddings):
    """Lightweight deterministic embeddings for chat and summary tests."""

    _WORDS = ("stack", "lifo", "queue", "fifo", "machine", "learning")

    def _vec(self, text: str) -> list[float]:
        lowered = text.lower()
        vec = [float(lowered.count(w)) for w in self._WORDS]
        norm = math.sqrt(sum(v * v for v in vec))
        return [v / norm for v in vec] if norm else [0.0] * len(self._WORDS)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


class _StubLLM:
    """Stub LangChain-compatible chat model with canned replies."""

    def __init__(
        self, replies: list[str] | None = None, should_fail: bool = False
    ) -> None:
        self._replies = list(replies or [])
        self._should_fail = should_fail
        self.calls: int = 0

    def invoke(self, _messages: list[object]) -> SimpleNamespace:
        self.calls += 1
        if self._should_fail:
            raise RuntimeError("Simulated API outage")
        content = self._replies.pop(0) if self._replies else "Not found in your notes."
        return SimpleNamespace(content=content)


def _seed_store(tmp_path: Path):
    store = get_vector_store(
        embedding_function=_SimpleEmbeddings(),
        persist_directory=str(tmp_path / "chroma"),
        collection_name="test_chat",
    )
    pdf = ProcessedPDF(
        filename="DS_Notes.pdf",
        document_hash="hash_ds",
        page_count=2,
        chunks=[
            Document(
                page_content="A stack follows the LIFO principle (Last In, First Out).",
                metadata={
                    "source": "DS_Notes.pdf",
                    "page": 1,
                    "document_hash": "hash_ds",
                    "chunk_index": 0,
                },
            ),
            Document(
                page_content="A queue follows the FIFO principle (First In, First Out).",
                metadata={
                    "source": "DS_Notes.pdf",
                    "page": 2,
                    "document_hash": "hash_ds",
                    "chunk_index": 1,
                },
            ),
        ],
    )
    add_processed_pdf(store, pdf)
    return store


def test_answer_question_returns_grounded_answer_and_citations(tmp_path: Path) -> None:
    """Verify valid answers strip USED_SOURCES tag and include exact citations."""
    store = _seed_store(tmp_path)
    llm = _StubLLM(["A stack follows the LIFO principle.\nUSED_SOURCES: [1]"])

    result = answer_question(
        question="What principle does a stack follow?",
        vector_store=store,
        llm=llm,
    )

    assert result["found"] is True
    assert result["answer"] == "A stack follows the LIFO principle."
    assert result["sources"] == [{"source": "DS_Notes.pdf", "page": 1}]


def test_unsupported_question_skips_llm_and_returns_not_found(tmp_path: Path) -> None:
    """Verify irrelevant questions return NOT_FOUND_MESSAGE without calling Gemini."""
    store = _seed_store(tmp_path)
    llm = _StubLLM(["Should not be called"])

    result = answer_question(
        question="What is machine learning?",
        vector_store=store,
        llm=llm,
    )

    assert llm.calls == 0
    assert result["found"] is False
    assert result["answer"] == NOT_FOUND_MESSAGE
    assert result["sources"] == []


def test_chat_api_error_is_wrapped_safely(tmp_path: Path) -> None:
    """Verify Gemini invocation failures raise ChatServiceError with safe messaging."""
    store = _seed_store(tmp_path)
    failing_llm = _StubLLM(should_fail=True)

    with pytest.raises(ChatServiceError, match="Unable to generate an answer"):
        answer_question(
            "What principle does a stack follow?", vector_store=store, llm=failing_llm
        )


def test_summarize_pdf_returns_10_bullets_across_batches(tmp_path: Path) -> None:
    """Verify multi-batch summarization combines key points into exactly 10 bullets."""
    store = _seed_store(tmp_path)
    bullets = [f"Key point {i}" for i in range(1, 11)]
    llm = _StubLLM(
        [
            json.dumps({"key_points": ["Stack uses LIFO"]}),
            json.dumps({"key_points": ["Queue uses FIFO"]}),
            json.dumps({"bullets": bullets}),
        ]
    )

    summary = summarize_pdf(
        vector_store=store,
        selected_source="DS_Notes.pdf",
        llm=llm,
        max_chars_per_batch=60,
    )
    assert summary == bullets
    assert llm.calls == 3


def test_summarize_pdf_rejects_wrong_bullet_count(tmp_path: Path) -> None:
    """Verify summary validation rejects fewer than 10 bullets."""
    store = _seed_store(tmp_path)
    llm = _StubLLM([json.dumps({"bullets": ["Only one bullet"]})])

    with pytest.raises(SummaryServiceError, match="10 valid bullet points"):
        summarize_pdf(vector_store=store, selected_source="DS_Notes.pdf", llm=llm)
