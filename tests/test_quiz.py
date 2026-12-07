"""Tests for 5-question MCQ quiz generation and validation."""

import json
import math
from pathlib import Path
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from services.pdf_service import ProcessedPDF
from services.quiz_service import QuizServiceError, generate_quiz
from services.vector_store import add_processed_pdf, get_vector_store


class _QuizEmbeddings(Embeddings):
    """Minimal deterministic embeddings for quiz tests."""

    def _vec(self, text: str) -> list[float]:
        val = float(len(text) or 1)
        norm = math.sqrt(val * val + 1.0)
        return [val / norm, 1.0 / norm]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


class _StubQuizLLM:
    """Stub LLM returning preconfigured quiz JSON strings."""

    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.calls = 0

    def invoke(self, _messages: list[object]) -> SimpleNamespace:
        self.calls += 1
        return SimpleNamespace(content=self._responses.pop(0))


def _valid_quiz_json(source: str = "DS.pdf", page: int = 1, count: int = 5) -> str:
    questions = [
        {
            "question": f"Sample question {i}?",
            "options": {
                "A": "Correct answer",
                "B": "Distractor 1",
                "C": "Distractor 2",
                "D": "Distractor 3",
            },
            "correct_answer": "A",
            "explanation": "Derived directly from the uploaded notes.",
            "source": source,
            "page": page,
        }
        for i in range(1, count + 1)
    ]
    return json.dumps({"insufficient_context": False, "questions": questions})


def _create_store_with_text(tmp_path: Path, text: str):
    store = get_vector_store(
        embedding_function=_QuizEmbeddings(),
        persist_directory=str(tmp_path / "chroma"),
        collection_name="test_quiz",
    )
    pdf = ProcessedPDF(
        filename="DS.pdf",
        document_hash="hash_quiz",
        page_count=1,
        chunks=[
            Document(
                page_content=text,
                metadata={
                    "source": "DS.pdf",
                    "page": 1,
                    "document_hash": "hash_quiz",
                    "chunk_index": 0,
                },
            )
        ],
    )
    add_processed_pdf(store, pdf)
    return store


def test_generate_quiz_validates_5_mcqs(tmp_path: Path) -> None:
    """Verify valid 5-MCQ payload passes validation with source and page metadata."""
    notes_text = (
        "A stack follows LIFO. Push adds an item and pop removes it. "
        "A queue follows FIFO. Enqueue adds at the rear and dequeue removes from the front. "
        "A linked list stores nodes with data and next pointers."
    )
    store = _create_store_with_text(tmp_path, notes_text)
    llm = _StubQuizLLM([_valid_quiz_json(source="DS.pdf", page=1, count=5)])

    questions = generate_quiz(vector_store=store, llm=llm)
    assert len(questions) == 5
    for q in questions:
        assert set(q["options"].keys()) == {"A", "B", "C", "D"}
        assert q["correct_answer"] == "A"
        assert q["source"] == "DS.pdf"
        assert q["page"] == 1


def test_generate_quiz_rejects_short_notes(tmp_path: Path) -> None:
    """Ensure notes without enough material fail before calling Gemini."""
    store = _create_store_with_text(tmp_path, "Too short.")
    llm = _StubQuizLLM([_valid_quiz_json()])

    with pytest.raises(ValueError, match="do not contain enough information"):
        generate_quiz(vector_store=store, llm=llm)
    assert llm.calls == 0


def test_generate_quiz_retries_and_rejects_invalid_question_count(
    tmp_path: Path,
) -> None:
    """Ensure malformed or non-5-question payloads retry and raise QuizServiceError."""
    notes_text = (
        "Detailed study notes about stacks, queues, linked lists, and trees. " * 4
    )
    store = _create_store_with_text(tmp_path, notes_text)
    llm = _StubQuizLLM(
        [
            _valid_quiz_json(count=3),
            _valid_quiz_json(count=4),
        ]
    )

    with pytest.raises(QuizServiceError, match="invalid format"):
        generate_quiz(vector_store=store, llm=llm, max_retries=1)
    assert llm.calls == 2
