"""Tests for PYQ Analyzer: upload, extraction, metadata tagging, and Chroma storage."""

import json
import math
from pathlib import Path
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from services.chat_service import answer_question
from services.pdf_service import ProcessedPDF
from services.pyq_service import (
    PYQServiceError,
    analyze_important_topics,
    extract_pyq_questions,
    extract_year_from_filename,
    generate_chapter_practice_set,
    generate_question_hint,
    generate_similar_questions,
    get_available_chapters,
    get_indexed_pyq_files,
    get_pyq_vector_store,
    get_stored_pyq_questions,
    prepare_pyq_upload,
    process_and_store_pyq,
    store_pyq_questions,
)
from services.quiz_service import generate_quiz
from services.summary_service import summarize_pdf
from services.vector_store import add_processed_pdf, get_vector_store

SAMPLE_PDF_PATH = Path(__file__).resolve().parent.parent / "notes" / "sample_notes.pdf"
SAMPLE_PYQ_PATH = Path(__file__).resolve().parent.parent / "notes" / "ML_2023.pdf"


class _DummyPyqEmbeddings(Embeddings):
    """Minimal local embeddings for testing pyq_questions without API calls."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[float(len(t) or 1), 1.0] for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return [float(len(text) or 1), 1.0]


class _StubPyqLLM:
    """Stub Gemini chat model returning canned PYQ extraction JSON."""

    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.calls = 0

    def invoke(self, _messages: list[object]) -> SimpleNamespace:
        self.calls += 1
        return SimpleNamespace(content=self._responses.pop(0))


def test_extract_year_from_filename() -> None:
    """Extract valid 4-digit years and reject filenames lacking a year."""
    assert extract_year_from_filename("ML_2023.pdf") == 2023
    assert extract_year_from_filename("2021-os-midsem.pdf") == 2021
    assert extract_year_from_filename("cs2024.pdf") == 2024

    for bad_name in ("ML_notes.pdf", "paper_99.pdf", "exam_12345.pdf"):
        with pytest.raises(ValueError, match="valid 4-digit year"):
            extract_year_from_filename(bad_name)


def test_prepare_pyq_upload_validates_pdf_and_extracts_year(tmp_path: Path) -> None:
    """Validate a PYQ PDF, extract year and pages, and reject invalid files."""
    pyq_store = get_pyq_vector_store(
        embedding_function=_DummyPyqEmbeddings(),
        persist_directory=str(tmp_path / "chroma"),
    )
    pdf_bytes = SAMPLE_PDF_PATH.read_bytes()

    result = prepare_pyq_upload("DS_2023.pdf", pdf_bytes, pyq_store)
    assert result["status"] == "ready"
    assert result["filename"] == "DS_2023.pdf"
    assert result["year"] == 2023
    assert result["page_count"] == 3
    assert len(result["pages"]) == 3

    with pytest.raises(ValueError, match="Only PDF files"):
        prepare_pyq_upload("DS_2023.txt", pdf_bytes, pyq_store)


def test_prepare_pyq_upload_detects_duplicate_in_pyq_collection_only(
    tmp_path: Path,
) -> None:
    """Verify SHA-256 duplicate detection in pyq_questions stays isolated from notes."""
    persist_dir = str(tmp_path / "chroma")
    embeddings = _DummyPyqEmbeddings()
    notes_store = get_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )
    pyq_store = get_pyq_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )

    pdf_bytes = SAMPLE_PDF_PATH.read_bytes()
    first = prepare_pyq_upload("DS_2023.pdf", pdf_bytes, pyq_store)
    assert first["status"] == "ready"

    pyq_store.add_documents(
        documents=[
            Document(
                page_content="Explain stack LIFO principle.",
                metadata={
                    "source_file": "DS_2023.pdf",
                    "document_hash": first["document_hash"],
                    "year": 2023,
                },
            )
        ],
        ids=[f"{first['document_hash']}:0"],
    )

    second = prepare_pyq_upload("DS_2023.pdf", pdf_bytes, pyq_store)
    assert second["status"] == "duplicate"
    assert get_indexed_pyq_files(pyq_store)[0]["source_file"] == "DS_2023.pdf"
    assert notes_store.get(include=[])["ids"] == []


def test_extract_pyq_questions_batches_and_handles_missing_metadata() -> None:
    """Batch extraction merges results and stores missing fields as 'unknown'."""
    pages = [
        (1, "Q1. Explain XGBoost with example. (10 marks)"),
        (2, "Q2. Explain KNN."),
    ]
    llm = _StubPyqLLM(
        [
            json.dumps(
                {
                    "questions": [
                        {
                            "question": "Explain XGBoost with example.",
                            "subject": "Machine Learning",
                            "chapter": "4",
                            "topic": "XGBoost",
                            "marks": 10,
                        }
                    ]
                }
            ),
            json.dumps(
                {
                    "questions": [
                        {
                            "question": "Explain KNN.",
                            "subject": None,
                            "chapter": None,
                            "topic": "KNN",
                            "marks": None,
                        }
                    ]
                }
            ),
        ]
    )

    extracted = extract_pyq_questions(
        pages=pages,
        filename="ML_2023.pdf",
        year=2023,
        document_hash="hash_ml_2023",
        llm=llm,
        max_chars_per_batch=40,
    )

    assert llm.calls == 2
    assert len(extracted) == 2
    assert extracted[0]["chapter"] == "4"
    assert extracted[0]["marks"] == 10
    assert extracted[0]["question_index"] == 0
    assert extracted[1]["subject"] == "unknown"
    assert extracted[1]["chapter"] == "unknown"
    assert extracted[1]["marks"] == "unknown"
    assert extracted[1]["question_index"] == 1


def test_process_and_store_pyq_persists_and_prevents_duplicates(tmp_path: Path) -> None:
    """Store extracted PYQs in pyq_questions and reuse on duplicate upload."""
    persist_dir = str(tmp_path / "chroma")
    embeddings = _DummyPyqEmbeddings()
    notes_store = get_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )
    pyq_store = get_pyq_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )

    llm = _StubPyqLLM(
        [
            json.dumps(
                {
                    "questions": [
                        {
                            "question": "What principle does a stack follow?",
                            "subject": "Data Structures",
                            "chapter": "1",
                            "topic": "Stack",
                            "marks": 5,
                        },
                        {
                            "question": "Explain FIFO in queues.",
                            "subject": "Data Structures",
                            "chapter": "2",
                            "topic": "Queue",
                            "marks": 10,
                        },
                    ]
                }
            )
        ]
    )

    pdf_bytes = SAMPLE_PDF_PATH.read_bytes()
    first = process_and_store_pyq("DS_2023.pdf", pdf_bytes, pyq_store, llm=llm)
    assert first["status"] == "indexed"
    assert first["question_count"] == 2
    assert llm.calls == 1

    stored = get_stored_pyq_questions(pyq_store)
    assert len(stored) == 2
    assert stored[0]["source_file"] == "DS_2023.pdf"
    assert stored[0]["year"] == 2023
    assert notes_store.get(include=[])["ids"] == []

    second = process_and_store_pyq("DS_2023.pdf", pdf_bytes, pyq_store, llm=llm)
    assert second["status"] == "duplicate"
    assert second["question_count"] == 2
    assert llm.calls == 1


def test_extract_pyq_questions_rejects_malformed_json_and_empty_results() -> None:
    """Retry malformed JSON and raise clear errors when invalid or empty."""
    pages = [(1, "Some unreadable exam text")]
    bad_llm = _StubPyqLLM(["not json", "{bad"])
    with pytest.raises(PYQServiceError, match="invalid PYQ question format"):
        extract_pyq_questions(
            pages=pages,
            filename="ML_2023.pdf",
            year=2023,
            document_hash="h1",
            llm=bad_llm,
            max_retries=1,
        )
    assert bad_llm.calls == 2

    empty_llm = _StubPyqLLM([json.dumps({"questions": []})])
    with pytest.raises(ValueError, match="No examination questions were found"):
        extract_pyq_questions(
            pages=pages,
            filename="ML_2023.pdf",
            year=2023,
            document_hash="h1",
            llm=empty_llm,
        )


def _seed_topic_records(pyq_store, rows: list[tuple[str, int, str]]) -> None:
    """Helper to store sample PYQ question records for topic analysis tests."""
    questions = [
        {
            "question": f"Sample question {idx} on {topic}",
            "year": year,
            "subject": "ML",
            "chapter": "1",
            "topic": topic,
            "marks": 10,
            "source_file": f"ML_{year}.pdf",
            "document_hash": f"hash_{year}_{idx}",
            "question_index": idx,
        }
        for idx, (topic, year, _) in enumerate(rows)
    ]
    store_pyq_questions(pyq_store, questions)


def test_analyze_important_topics_normalizes_counts_and_sorts(tmp_path: Path) -> None:
    """Normalize topic spacing/case, sort descending, and cap top_topics at 5."""
    pyq_store = get_pyq_vector_store(
        embedding_function=_DummyPyqEmbeddings(),
        persist_directory=str(tmp_path / "chroma"),
    )
    _seed_topic_records(
        pyq_store,
        [
            ("XGBoost", 2021, "a"),
            ("  xgboost ", 2022, "b"),
            ("XGBoost", 2023, "c"),
            ("Random Forest", 2022, "d"),
            ("random  forest", 2024, "e"),
            ("KNN", 2021, "f"),
            ("SVM", 2022, "g"),
            ("Decision Trees", 2023, "h"),
            ("PCA", 2020, "i"),
        ],
    )

    analysis = analyze_important_topics(pyq_store)
    assert len(analysis["all_topics"]) == 6
    assert len(analysis["top_topics"]) == 5
    assert analysis["top_topics"][0] == {
        "Topic": "XGBoost",
        "Frequency": 3,
        "Years": "2021, 2022, 2023",
    }
    assert analysis["top_topics"][1]["Frequency"] == 2
    assert analysis["top_topics"][1]["Years"] == "2022, 2024"


def test_analyze_important_topics_handles_fewer_than_five_topics(
    tmp_path: Path,
) -> None:
    """Exclude 'unknown' topics and return available topics when fewer than 5 exist."""
    pyq_store = get_pyq_vector_store(
        embedding_function=_DummyPyqEmbeddings(),
        persist_directory=str(tmp_path / "chroma"),
    )
    _seed_topic_records(
        pyq_store,
        [
            ("Stacks", 2022, "a"),
            ("Queues", 2023, "b"),
            ("unknown", 2023, "c"),
        ],
    )

    analysis = analyze_important_topics(pyq_store)
    assert len(analysis["top_topics"]) == 2
    assert {row["Topic"] for row in analysis["top_topics"]} == {"Stacks", "Queues"}


def test_analyze_important_topics_empty_store_raises_friendly_error(
    tmp_path: Path,
) -> None:
    """Raise a user-friendly ValueError when no PYQs have been uploaded."""
    pyq_store = get_pyq_vector_store(
        embedding_function=_DummyPyqEmbeddings(),
        persist_directory=str(tmp_path / "chroma"),
    )
    with pytest.raises(ValueError, match="No PYQ papers uploaded yet"):
        analyze_important_topics(pyq_store)


class _TopicMatchEmbeddings(Embeddings):
    """Deterministic keyword embeddings for testing notes-grounded PYQ features."""

    _WORDS = ("xgboost", "boosting", "missing", "stack", "lifo")

    def _vec(self, text: str) -> list[float]:
        lowered = text.lower()
        vec = [float(lowered.count(w)) for w in self._WORDS]
        norm = math.sqrt(sum(v * v for v in vec))
        return [v / norm for v in vec] if norm else [0.0] * len(self._WORDS)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


def _seed_ml_notes(notes_store) -> None:
    """Seed supporting study notes in study_buddy_notes for Phase 5 tests."""
    add_processed_pdf(
        notes_store,
        ProcessedPDF(
            filename="ML_Notes.pdf",
            document_hash="hash_ml_notes",
            page_count=1,
            chunks=[
                Document(
                    page_content=(
                        "XGBoost is a gradient boosting algorithm that handles missing "
                        "values automatically using sparsity-aware split finding."
                    ),
                    metadata={
                        "source": "ML_Notes.pdf",
                        "page": 1,
                        "document_hash": "hash_ml_notes",
                        "chunk_index": 0,
                    },
                )
            ],
        ),
    )


def test_generate_similar_questions_grounded_in_notes_and_pyq(tmp_path: Path) -> None:
    """Generate 3-5 similar questions using both selected PYQ and supporting notes."""
    persist_dir = str(tmp_path / "chroma")
    embeddings = _TopicMatchEmbeddings()
    notes_store = get_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )
    pyq_store = get_pyq_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )
    _seed_ml_notes(notes_store)

    selected_pyq = {
        "question": "Explain XGBoost with a suitable example.",
        "topic": "XGBoost",
        "chapter": "4",
        "marks": 10,
    }
    llm = _StubPyqLLM(
        [
            json.dumps(
                {
                    "insufficient_context": False,
                    "questions": [
                        {
                            "question": "Explain how XGBoost handles missing values.",
                            "topic": "XGBoost",
                            "marks": 10,
                        },
                        {
                            "question": "Describe sparsity-aware split finding in XGBoost.",
                            "topic": "XGBoost",
                            "marks": 10,
                        },
                        {
                            "question": "Compare gradient boosting with XGBoost.",
                            "topic": "XGBoost",
                            "marks": 10,
                        },
                    ],
                }
            )
        ]
    )

    generated = generate_similar_questions(
        notes_store=notes_store,
        pyq_store=pyq_store,
        selected_pyq=selected_pyq,
        llm=llm,
    )
    assert llm.calls == 1
    assert 3 <= len(generated) <= 5
    assert all(item["topic"] == "XGBoost" for item in generated)
    assert all(item["marks"] == 10 for item in generated)


def test_generate_similar_questions_fails_when_notes_unavailable(
    tmp_path: Path,
) -> None:
    """Stop before calling Gemini when no supporting notes match the topic."""
    persist_dir = str(tmp_path / "chroma")
    embeddings = _TopicMatchEmbeddings()
    notes_store = get_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )
    pyq_store = get_pyq_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )
    _seed_ml_notes(notes_store)

    llm = _StubPyqLLM(["should not be invoked"])
    with pytest.raises(ValueError, match="Supporting notes are unavailable"):
        generate_similar_questions(
            notes_store=notes_store,
            pyq_store=pyq_store,
            manual_topic="Quantum Computing",
            llm=llm,
        )
    assert llm.calls == 0


def test_generate_question_hint_uses_notes_or_warns_when_missing(
    tmp_path: Path,
) -> None:
    """Return a concise grounded hint when notes match, or warn when missing."""
    embeddings = _TopicMatchEmbeddings()
    notes_store = get_vector_store(
        embedding_function=embeddings,
        persist_directory=str(tmp_path / "chroma"),
    )
    _seed_ml_notes(notes_store)

    hint_llm = _StubPyqLLM(
        ["Think about how XGBoost learns a default split direction for missing data."]
    )
    hint = generate_question_hint(
        question_text="Explain how XGBoost handles missing values.",
        topic="XGBoost",
        notes_store=notes_store,
        llm=hint_llm,
    )
    assert "sparsity" in hint or "default split" in hint
    assert hint_llm.calls == 1

    with pytest.raises(ValueError, match="No hint is available"):
        generate_question_hint(
            question_text="Explain quantum entanglement.",
            topic="Quantum",
            notes_store=notes_store,
            llm=hint_llm,
        )
    assert hint_llm.calls == 1


def _seed_chapter_four_pyqs(pyq_store) -> None:
    """Seed Chapter 4 and Chapter 2 PYQ questions for practice set tests."""
    store_pyq_questions(
        pyq_store,
        [
            {
                "question": "Explain XGBoost with example.",
                "year": 2023,
                "subject": "ML",
                "chapter": "4",
                "topic": "XGBoost",
                "marks": 10,
                "source_file": "ML_2023.pdf",
                "document_hash": "hash_ch4",
                "question_index": 0,
            },
            {
                "question": "Explain gradient boosting.",
                "year": 2022,
                "subject": "ML",
                "chapter": "4",
                "topic": "Boosting",
                "marks": 5,
                "source_file": "ML_2022.pdf",
                "document_hash": "hash_ch4_2",
                "question_index": 0,
            },
            {
                "question": "Define stacks.",
                "year": 2021,
                "subject": "DS",
                "chapter": "2",
                "topic": "Stack",
                "marks": 5,
                "source_file": "DS_2021.pdf",
                "document_hash": "hash_ch2",
                "question_index": 0,
            },
        ],
    )


def test_generate_chapter_practice_set_validates_5_questions_and_mix(
    tmp_path: Path,
) -> None:
    """Generate 5 chapter-locked questions with valid difficulty and 5/10 marks mix."""
    persist_dir = str(tmp_path / "chroma")
    embeddings = _TopicMatchEmbeddings()
    notes_store = get_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )
    pyq_store = get_pyq_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )
    _seed_ml_notes(notes_store)
    _seed_chapter_four_pyqs(pyq_store)

    assert get_available_chapters(pyq_store) == ["2", "4"]

    practice_payload = {
        "insufficient_context": False,
        "questions": [
            {
                "question": "Explain the working of XGBoost.",
                "chapter": "4",
                "topic": "XGBoost",
                "marks": 10,
                "difficulty": "Hard",
            },
            {
                "question": "Define gradient boosting.",
                "chapter": "4",
                "topic": "Boosting",
                "marks": 5,
                "difficulty": "Easy",
            },
            {
                "question": "How does XGBoost handle missing values?",
                "chapter": "4",
                "topic": "XGBoost",
                "marks": 10,
                "difficulty": "Medium",
            },
            {
                "question": "State one advantage of sparsity-aware split finding.",
                "chapter": "4",
                "topic": "XGBoost",
                "marks": 5,
                "difficulty": "Easy",
            },
            {
                "question": "Compare gradient boosting and XGBoost split handling.",
                "chapter": "4",
                "topic": "Boosting",
                "marks": 10,
                "difficulty": "Medium",
            },
        ],
    }
    llm = _StubPyqLLM([json.dumps(practice_payload)])

    practice_set = generate_chapter_practice_set(
        notes_store=notes_store,
        pyq_store=pyq_store,
        selected_chapter="4",
        llm=llm,
    )
    assert len(practice_set) == 5
    assert all(item["chapter"] == "4" for item in practice_set)
    assert {item["marks"] for item in practice_set} == {5, 10}
    assert {item["difficulty"] for item in practice_set} <= {"Easy", "Medium", "Hard"}


def test_generate_chapter_practice_set_rejects_wrong_chapter_or_bad_mix(
    tmp_path: Path,
) -> None:
    """Reject cross-chapter output or non-mixed marks and retry cleanly."""
    persist_dir = str(tmp_path / "chroma")
    embeddings = _TopicMatchEmbeddings()
    notes_store = get_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )
    pyq_store = get_pyq_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )
    _seed_ml_notes(notes_store)
    _seed_chapter_four_pyqs(pyq_store)

    wrong_chapter_payload = {
        "insufficient_context": False,
        "questions": [
            {
                "question": f"Question {i}",
                "chapter": "2" if i == 1 else "4",
                "topic": "XGBoost",
                "marks": 5 if i % 2 == 0 else 10,
                "difficulty": "Medium",
            }
            for i in range(1, 6)
        ],
    }
    no_mix_payload = {
        "insufficient_context": False,
        "questions": [
            {
                "question": f"Question {i}",
                "chapter": "4",
                "topic": "XGBoost",
                "marks": 10,
                "difficulty": "Hard",
            }
            for i in range(1, 6)
        ],
    }
    llm = _StubPyqLLM([json.dumps(wrong_chapter_payload), json.dumps(no_mix_payload)])

    with pytest.raises(PYQServiceError, match="invalid format"):
        generate_chapter_practice_set(
            notes_store=notes_store,
            pyq_store=pyq_store,
            selected_chapter="4",
            llm=llm,
            max_retries=1,
        )
    assert llm.calls == 2


def test_generate_chapter_practice_set_requires_notes_and_matching_chapter(
    tmp_path: Path,
) -> None:
    """Stop early when chapter is empty, missing from PYQs, or lacks notes."""
    persist_dir = str(tmp_path / "chroma")
    embeddings = _TopicMatchEmbeddings()
    notes_store = get_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )
    pyq_store = get_pyq_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )
    _seed_ml_notes(notes_store)
    _seed_chapter_four_pyqs(pyq_store)
    llm = _StubPyqLLM(["should not be invoked"])

    with pytest.raises(ValueError, match="select a chapter"):
        generate_chapter_practice_set(notes_store, pyq_store, "", llm=llm)

    with pytest.raises(ValueError, match="No PYQ questions found for Chapter 9"):
        generate_chapter_practice_set(notes_store, pyq_store, "9", llm=llm)

    with pytest.raises(ValueError, match="Supporting notes for Chapter 2"):
        generate_chapter_practice_set(notes_store, pyq_store, "2", llm=llm)

    assert llm.calls == 0


def test_acceptance_pyq_10_questions_workflow_and_persistence(tmp_path: Path) -> None:
    """Acceptance Test 1-4: 10-question ML_2023.pdf extraction, persistence, and practice."""
    persist_dir = str(tmp_path / "chroma")
    embeddings = _TopicMatchEmbeddings()
    notes_store = get_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )
    pyq_store = get_pyq_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )
    _seed_ml_notes(notes_store)

    ten_questions = [
        {
            "question": f"Q{i}. Explain ML concept {i}.",
            "subject": "Machine Learning",
            "chapter": "4" if i >= 8 else str((i - 1) % 3 + 1),
            "topic": "XGBoost" if i == 9 else f"Topic {i % 6}",
            "marks": 10 if i % 2 == 0 else 5,
        }
        for i in range(1, 11)
    ]
    extraction_llm = _StubPyqLLM([json.dumps({"questions": ten_questions})])

    uploaded = process_and_store_pyq(
        "ML_2023.pdf",
        SAMPLE_PYQ_PATH.read_bytes(),
        pyq_store,
        llm=extraction_llm,
    )
    assert uploaded["year"] == 2023
    assert uploaded["question_count"] == 10

    reopened_pyq = get_pyq_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )
    persisted = get_stored_pyq_questions(reopened_pyq)
    assert len(persisted) == 10

    topics = analyze_important_topics(reopened_pyq)
    assert len(topics["top_topics"]) == 5
    assert topics["all_topics"][0]["Frequency"] >= topics["all_topics"][-1]["Frequency"]


def test_acceptance_existing_notes_modes_regression_and_isolation(
    tmp_path: Path,
) -> None:
    """Acceptance Test 5: Existing Chat, Quiz, and Summary work with isolated collections."""
    persist_dir = str(tmp_path / "chroma")
    embeddings = _TopicMatchEmbeddings()
    notes_store = get_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )
    pyq_store = get_pyq_vector_store(
        embedding_function=embeddings,
        persist_directory=persist_dir,
    )

    add_processed_pdf(
        notes_store,
        ProcessedPDF(
            filename="DS_Notes.pdf",
            document_hash="hash_ds_reg",
            page_count=1,
            chunks=[
                Document(
                    page_content=(
                        "A stack follows the LIFO principle (Last In, First Out). "
                        "Push adds an item to the top and pop removes the top item. "
                        "Stacks are used for function calls and undo operations."
                    ),
                    metadata={
                        "source": "DS_Notes.pdf",
                        "page": 1,
                        "document_hash": "hash_ds_reg",
                        "chunk_index": 0,
                    },
                )
            ],
        ),
    )
    _seed_chapter_four_pyqs(pyq_store)

    chat_llm = _StubPyqLLM(["A stack follows the LIFO principle.\nUSED_SOURCES: [1]"])
    chat_res = answer_question(
        "What principle does a stack follow?", notes_store, llm=chat_llm
    )
    assert chat_res["found"] is True
    assert chat_res["sources"] == [{"source": "DS_Notes.pdf", "page": 1}]

    quiz_llm = _StubPyqLLM(
        [
            json.dumps(
                {
                    "insufficient_context": False,
                    "questions": [
                        {
                            "question": f"Stack Q{i}?",
                            "options": {
                                "A": "LIFO",
                                "B": "FIFO",
                                "C": "Tree",
                                "D": "Graph",
                            },
                            "correct_answer": "A",
                            "explanation": "Stacks follow LIFO.",
                            "source": "DS_Notes.pdf",
                            "page": 1,
                        }
                        for i in range(1, 6)
                    ],
                }
            )
        ]
    )
    quiz = generate_quiz(notes_store, selected_source="DS_Notes.pdf", llm=quiz_llm)
    assert len(quiz) == 5

    summary_llm = _StubPyqLLM(
        [json.dumps({"bullets": [f"Bullet {i}" for i in range(1, 11)]})]
    )
    bullets = summarize_pdf(
        notes_store, selected_source="DS_Notes.pdf", llm=summary_llm
    )
    assert len(bullets) == 10

    assert len(notes_store.get(include=[])["ids"]) == 1
    assert len(pyq_store.get(include=[])["ids"]) == 3
