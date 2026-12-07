"""PYQ Analyzer upload, year extraction, question extraction, and storage service."""

import re
from collections import Counter
from pathlib import Path
from typing import Any

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from config.settings import CHROMA_PERSIST_DIR, PYQ_COLLECTION_NAME
from prompts.pyq_prompt import (
    CHAPTER_PRACTICE_SYSTEM_PROMPT,
    HINT_SYSTEM_PROMPT,
    PYQ_EXTRACTION_SYSTEM_PROMPT,
    SIMILAR_QUESTIONS_SYSTEM_PROMPT,
    build_chapter_practice_user_prompt,
    build_hint_user_prompt,
    build_pyq_extraction_user_prompt,
    build_similar_questions_user_prompt,
)
from services.chat_service import create_chat_model, extract_response_text
from services.pdf_service import extract_pages_from_pdf
from services.retrieval_service import (
    format_context_for_prompt,
    retrieve_relevant_chunks,
)
from services.vector_store import VectorStoreError, document_exists, get_vector_store
from utils.file_utils import compute_sha256
from utils.validation import extract_json_object

_YEAR_PATTERN = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")


class PYQServiceError(RuntimeError):
    """Raised when Gemini fails or returns invalid PYQ extraction output."""


def extract_year_from_filename(filename: str) -> int:
    """Extract a valid four-digit examination year from a PYQ PDF filename."""
    stem = Path(filename).stem
    matches = _YEAR_PATTERN.findall(stem)
    if not matches:
        raise ValueError(
            f"Filename '{filename}' must include a valid 4-digit year (e.g., ML_2023.pdf)."
        )
    return int(matches[-1])


def get_pyq_vector_store(
    embedding_function: Embeddings | None = None,
    persist_directory: str = CHROMA_PERSIST_DIR,
) -> Chroma:
    """Open or reuse the persistent ChromaDB collection dedicated to PYQ questions."""
    return get_vector_store(
        embedding_function=embedding_function,
        persist_directory=persist_directory,
        collection_name=PYQ_COLLECTION_NAME,
    )


def prepare_pyq_upload(
    filename: str,
    file_bytes: bytes,
    pyq_store: Chroma,
) -> dict[str, Any]:
    """Validate a PYQ PDF, extract its year and pages, and check for duplicates."""
    year = extract_year_from_filename(filename)
    page_count, pages = extract_pages_from_pdf(filename, file_bytes)
    document_hash = compute_sha256(file_bytes)

    if document_exists(pyq_store, document_hash):
        return {
            "status": "duplicate",
            "filename": filename,
            "year": year,
            "page_count": page_count,
            "document_hash": document_hash,
            "pages": [],
        }

    return {
        "status": "ready",
        "filename": filename,
        "year": year,
        "page_count": page_count,
        "document_hash": document_hash,
        "pages": pages,
    }


def _batch_pyq_pages(
    pages: list[tuple[int, str]],
    max_chars_per_batch: int = 10000,
) -> list[str]:
    """Group extracted PDF pages into character-bounded prompt batches."""
    batches: list[str] = []
    current_parts: list[str] = []
    current_chars = 0

    for page_num, text in pages:
        block = f"--- Page {page_num} ---\n{text}"
        if current_parts and current_chars + len(block) > max_chars_per_batch:
            batches.append("\n\n".join(current_parts))
            current_parts = []
            current_chars = 0
        current_parts.append(block)
        current_chars += len(block)

    if current_parts:
        batches.append("\n\n".join(current_parts))
    return batches


def _clean_metadata_str(value: Any) -> str:
    """Normalize optional metadata text to a non-empty string or 'unknown'."""
    if value is None:
        return "unknown"
    text = str(value).strip()
    if not text or text.lower() in {"null", "none", "n/a", "na"}:
        return "unknown"
    return text


def _clean_marks(value: Any) -> int | str:
    """Normalize marks to a positive integer when valid, otherwise 'unknown'."""
    if value is None or isinstance(value, bool):
        return "unknown"
    if isinstance(value, int):
        return value if value > 0 else "unknown"

    match = re.search(r"\d+", str(value))
    if match:
        parsed = int(match.group())
        return parsed if parsed > 0 else "unknown"
    return "unknown"


def validate_extracted_questions(
    payload: dict[str, Any],
    filename: str,
    year: int,
    document_hash: str,
    start_index: int = 0,
) -> list[dict[str, Any]]:
    """Validate structured question JSON and normalize missing metadata to 'unknown'."""
    raw_questions = payload.get("questions")
    if not isinstance(raw_questions, list):
        raise TypeError("Expected 'questions' to be a list in Gemini output.")

    records: list[dict[str, Any]] = []
    next_index = start_index
    for item in raw_questions:
        if not isinstance(item, dict):
            raise TypeError("Each extracted question entry must be a JSON object.")

        question_text = str(item.get("question", "")).strip()
        if not question_text:
            continue

        records.append(
            {
                "question": question_text,
                "year": int(year),
                "subject": _clean_metadata_str(item.get("subject")),
                "chapter": _clean_metadata_str(item.get("chapter")),
                "topic": _clean_metadata_str(item.get("topic")),
                "marks": _clean_marks(item.get("marks")),
                "source_file": filename,
                "document_hash": document_hash,
                "question_index": next_index,
            }
        )
        next_index += 1

    return records


def extract_pyq_questions(
    pages: list[tuple[int, str]],
    filename: str,
    year: int,
    document_hash: str,
    llm: BaseChatModel | None = None,
    max_chars_per_batch: int = 10000,
    max_retries: int = 1,
) -> list[dict[str, Any]]:
    """Use Gemini in batches to extract and tag individual questions from PYQ pages."""
    batches = _batch_pyq_pages(pages, max_chars_per_batch=max_chars_per_batch)
    model = llm or create_chat_model(
        temperature=0.0,
        response_mime_type="application/json",
    )

    all_records: list[dict[str, Any]] = []
    seen_questions: set[str] = set()

    for batch_text in batches:
        messages = [
            SystemMessage(content=PYQ_EXTRACTION_SYSTEM_PROMPT),
            HumanMessage(
                content=build_pyq_extraction_user_prompt(filename, year, batch_text)
            ),
        ]

        batch_records: list[dict[str, Any]] | None = None
        last_error: Exception | None = None

        for _ in range(max_retries + 1):
            try:
                raw_response = model.invoke(messages)
            except Exception as exc:
                raise PYQServiceError(
                    "Unable to extract PYQ questions with Gemini right now. Please try again."
                ) from exc

            try:
                payload = extract_json_object(extract_response_text(raw_response))
                batch_records = validate_extracted_questions(
                    payload=payload,
                    filename=filename,
                    year=year,
                    document_hash=document_hash,
                    start_index=len(all_records),
                )
                break
            except (ValueError, TypeError) as exc:
                last_error = exc

        if batch_records is None:
            raise PYQServiceError(
                "Gemini returned an invalid PYQ question format. Please try again."
            ) from last_error

        for record in batch_records:
            normalized_key = re.sub(r"\s+", " ", record["question"].lower()).strip()
            if normalized_key in seen_questions:
                continue
            seen_questions.add(normalized_key)
            record["question_index"] = len(all_records)
            all_records.append(record)

    if not all_records:
        raise ValueError(f"No examination questions were found in '{filename}'.")

    return all_records


def store_pyq_questions(
    pyq_store: Chroma,
    questions: list[dict[str, Any]],
) -> int:
    """Embed and store extracted PYQ questions in the pyq_questions Chroma collection."""
    if not questions:
        return 0

    documents: list[Document] = []
    ids: list[str] = []
    for item in questions:
        documents.append(
            Document(
                page_content=item["question"],
                metadata={
                    "source_file": item["source_file"],
                    "document_hash": item["document_hash"],
                    "year": int(item["year"]),
                    "subject": item["subject"],
                    "chapter": item["chapter"],
                    "topic": item["topic"],
                    "marks": item["marks"],
                    "question_index": int(item["question_index"]),
                },
            )
        )
        ids.append(f"{item['document_hash']}:q:{item['question_index']}")

    try:
        pyq_store.add_documents(documents=documents, ids=ids)
    except Exception as exc:
        raise VectorStoreError(
            "Failed to generate embeddings or save PYQ questions to ChromaDB."
        ) from exc

    return len(documents)


def get_stored_pyq_questions(
    pyq_store: Chroma,
    document_hash: str | None = None,
) -> list[dict[str, Any]]:
    """Fetch stored PYQ questions and metadata from the pyq_questions collection."""
    try:
        kwargs: dict[str, Any] = {"include": ["documents", "metadatas"]}
        if document_hash:
            kwargs["where"] = {"document_hash": document_hash}
        raw = pyq_store.get(**kwargs)
    except Exception as exc:
        raise VectorStoreError("Failed to load PYQ questions from ChromaDB.") from exc

    texts = raw.get("documents") or []
    metadatas = raw.get("metadatas") or []
    records: list[dict[str, Any]] = []
    for text, meta in zip(texts, metadatas, strict=False):
        if not text or not meta:
            continue
        records.append(
            {
                "question": text,
                "year": meta.get("year", "unknown"),
                "subject": meta.get("subject", "unknown"),
                "chapter": meta.get("chapter", "unknown"),
                "topic": meta.get("topic", "unknown"),
                "marks": meta.get("marks", "unknown"),
                "source_file": meta.get("source_file", "Unknown.pdf"),
                "document_hash": meta.get("document_hash", ""),
                "question_index": int(meta.get("question_index", 0)),
            }
        )

    return sorted(
        records,
        key=lambda r: (
            -int(r["year"]) if str(r["year"]).isdigit() else 0,
            str(r["source_file"]).lower(),
            r["question_index"],
        ),
    )


def process_and_store_pyq(
    filename: str,
    file_bytes: bytes,
    pyq_store: Chroma,
    llm: BaseChatModel | None = None,
) -> dict[str, Any]:
    """Validate, extract, embed, and store a PYQ PDF in pyq_questions."""
    upload_info = prepare_pyq_upload(filename, file_bytes, pyq_store)
    if upload_info["status"] == "duplicate":
        existing = get_stored_pyq_questions(
            pyq_store, document_hash=upload_info["document_hash"]
        )
        return {
            "status": "duplicate",
            "filename": upload_info["filename"],
            "year": upload_info["year"],
            "page_count": upload_info["page_count"],
            "question_count": len(existing),
            "questions": existing,
        }

    questions = extract_pyq_questions(
        pages=upload_info["pages"],
        filename=upload_info["filename"],
        year=upload_info["year"],
        document_hash=upload_info["document_hash"],
        llm=llm,
    )
    stored_count = store_pyq_questions(pyq_store, questions)
    return {
        "status": "indexed",
        "filename": upload_info["filename"],
        "year": upload_info["year"],
        "page_count": upload_info["page_count"],
        "question_count": stored_count,
        "questions": questions,
    }


def get_indexed_pyq_files(pyq_store: Chroma) -> list[dict[str, Any]]:
    """Return a summary of PYQ PDFs currently stored in the pyq_questions collection."""
    try:
        data = pyq_store.get(include=["metadatas"])
    except Exception as exc:
        raise VectorStoreError(
            "Failed to read stored PYQ records from ChromaDB."
        ) from exc

    grouped: dict[str, dict[str, Any]] = {}
    for meta in data.get("metadatas") or []:
        if not meta:
            continue
        doc_hash = str(meta.get("document_hash", ""))
        source_file = str(meta.get("source_file", "Unknown.pdf"))
        year = meta.get("year", "Unknown")

        entry = grouped.setdefault(
            doc_hash or source_file,
            {
                "source_file": source_file,
                "year": year,
                "document_hash": doc_hash,
                "question_count": 0,
            },
        )
        entry["question_count"] += 1

    return sorted(
        grouped.values(),
        key=lambda item: (str(item["year"]), item["source_file"].lower()),
        reverse=True,
    )


def _normalize_topic_key(topic: str) -> str:
    """Normalize topic spacing and casing for frequency grouping."""
    return re.sub(r"\s+", " ", topic.strip()).lower()


def _pick_display_topic(variants: Counter[str]) -> str:
    """Choose the cleanest display label among observed casing variants."""
    return min(variants.items(), key=lambda kv: (-kv[1], kv[0].islower(), kv[0]))[0]


def analyze_important_topics(pyq_store: Chroma) -> dict[str, Any]:
    """Count normalized PYQ topics, sort descending by frequency, and return top 5."""
    records = get_stored_pyq_questions(pyq_store)
    if not records:
        raise ValueError(
            "No PYQ papers uploaded yet. Upload and process a PYQ PDF first."
        )

    grouped: dict[str, dict[str, Any]] = {}
    for record in records:
        raw_topic = re.sub(r"\s+", " ", str(record.get("topic", "")).strip())
        norm_key = _normalize_topic_key(raw_topic)
        if not norm_key or norm_key == "unknown":
            continue

        entry = grouped.setdefault(
            norm_key,
            {
                "variants": Counter(),
                "count": 0,
                "years": set(),
            },
        )
        entry["variants"][raw_topic] += 1
        entry["count"] += 1
        year_val = str(record.get("year", "")).strip()
        if year_val.isdigit():
            entry["years"].add(int(year_val))

    if not grouped:
        raise ValueError(
            "No identifiable topics were found in the uploaded PYQ questions."
        )

    rows: list[dict[str, Any]] = []
    for entry in grouped.values():
        sorted_years = sorted(entry["years"])
        rows.append(
            {
                "Topic": _pick_display_topic(entry["variants"]),
                "Frequency": entry["count"],
                "Years": ", ".join(str(y) for y in sorted_years) or "unknown",
                "_latest_year": max(sorted_years) if sorted_years else 0,
            }
        )

    rows.sort(
        key=lambda item: (
            -item["Frequency"],
            -item["_latest_year"],
            item["Topic"].lower(),
        )
    )
    cleaned_rows = [
        {
            "Topic": row["Topic"],
            "Frequency": row["Frequency"],
            "Years": row["Years"],
        }
        for row in rows
    ]

    return {
        "all_topics": cleaned_rows,
        "top_topics": cleaned_rows[:5],
    }


def validate_similar_questions(
    payload: dict[str, Any],
    default_topic: str,
    default_marks: int | str,
) -> list[dict[str, Any]]:
    """Validate 3-5 generated similar questions from structured Gemini JSON."""
    if payload.get("insufficient_context"):
        reason = str(
            payload.get(
                "reason",
                "Supporting notes do not contain enough detail to generate similar questions.",
            )
        ).strip()
        raise ValueError(reason)

    raw_questions = payload.get("questions")
    if not isinstance(raw_questions, list) or not (3 <= len(raw_questions) <= 5):
        raise ValueError("Similar questions output must contain between 3 and 5 items.")

    validated: list[dict[str, Any]] = []
    for index, item in enumerate(raw_questions, start=1):
        if not isinstance(item, dict):
            raise TypeError(f"Similar question {index} has an invalid format.")

        q_text = str(item.get("question", "")).strip()
        if not q_text:
            raise ValueError(f"Similar question {index} is missing question text.")

        topic = _clean_metadata_str(item.get("topic"))
        if topic == "unknown":
            topic = default_topic

        marks = _clean_marks(item.get("marks"))
        if marks == "unknown" and default_marks != "unknown":
            marks = default_marks

        validated.append(
            {
                "question": q_text,
                "topic": topic,
                "marks": marks,
            }
        )

    return validated


def _find_matching_pyq_context(
    pyq_store: Chroma | None,
    topic: str,
) -> tuple[str, int | str]:
    """Find matching stored PYQs for a manual topic to preserve exam style."""
    if pyq_store is None:
        return f"Topic focus: {topic}", "unknown"

    records = get_stored_pyq_questions(pyq_store)
    topic_norm = _normalize_topic_key(topic)
    matched = [
        r
        for r in records
        if topic_norm in _normalize_topic_key(str(r.get("topic", "")))
        or topic_norm in str(r.get("question", "")).lower()
    ]
    if not matched:
        return f"Topic focus: {topic}", "unknown"

    sample_lines = [
        f"- {r['question']} (Topic: {r['topic']}, Marks: {r['marks']})"
        for r in matched[:3]
    ]
    return "\n".join(sample_lines), matched[0].get("marks", "unknown")


def generate_similar_questions(
    notes_store: Chroma | None,
    pyq_store: Chroma | None,
    selected_pyq: dict[str, Any] | None = None,
    manual_topic: str = "",
    llm: BaseChatModel | None = None,
    max_retries: int = 1,
) -> list[dict[str, Any]]:
    """Generate 3-5 similar exam questions grounded in pyq_questions and notes."""
    cleaned_topic = re.sub(r"\s+", " ", manual_topic.strip())
    if selected_pyq is None and not cleaned_topic:
        raise ValueError("Please select an existing PYQ question or enter a topic.")

    if selected_pyq is not None:
        target_topic = cleaned_topic or str(selected_pyq.get("topic", "unknown"))
        if target_topic == "unknown":
            target_topic = "Selected PYQ Topic"
        target_marks = selected_pyq.get("marks", "unknown")
        reference_text = (
            f"Question: {selected_pyq['question']}\n"
            f"Topic: {selected_pyq.get('topic', 'unknown')} | "
            f"Chapter: {selected_pyq.get('chapter', 'unknown')} | "
            f"Marks: {target_marks}"
        )
        search_query = f"{target_topic} {selected_pyq['question']}"
    else:
        target_topic = cleaned_topic
        reference_text, target_marks = _find_matching_pyq_context(
            pyq_store, target_topic
        )
        search_query = target_topic

    if notes_store is None:
        raise ValueError(
            "Supporting notes are unavailable. Upload notes PDFs before generating similar questions."
        )

    retrieval = retrieve_relevant_chunks(
        vector_store=notes_store,
        query=search_query,
    )
    if not retrieval.is_relevant or not retrieval.documents:
        raise ValueError(
            "Supporting notes are unavailable for this topic in your uploaded notes."
        )

    notes_context = format_context_for_prompt(retrieval.documents)
    model = llm or create_chat_model(
        temperature=0.2,
        response_mime_type="application/json",
    )
    messages = [
        SystemMessage(content=SIMILAR_QUESTIONS_SYSTEM_PROMPT),
        HumanMessage(
            content=build_similar_questions_user_prompt(
                reference_pyq=reference_text,
                topic=target_topic,
                marks=target_marks,
                notes_context=notes_context,
            )
        ),
    ]

    last_error: Exception | None = None
    for _ in range(max_retries + 1):
        try:
            raw_response = model.invoke(messages)
        except Exception as exc:
            raise PYQServiceError(
                "Unable to generate similar questions from Gemini right now. Please try again."
            ) from exc

        try:
            payload = extract_json_object(extract_response_text(raw_response))
        except (ValueError, TypeError) as exc:
            last_error = exc
            continue

        if payload.get("insufficient_context"):
            raise ValueError(
                str(
                    payload.get(
                        "reason",
                        "Supporting notes do not contain enough detail to generate similar questions.",
                    )
                ).strip()
            )

        try:
            return validate_similar_questions(
                payload=payload,
                default_topic=target_topic,
                default_marks=target_marks,
            )
        except (ValueError, TypeError) as exc:
            last_error = exc

    raise PYQServiceError(
        "Similar question generation returned an invalid format. Please try again."
    ) from last_error


def generate_question_hint(
    question_text: str,
    topic: str,
    notes_store: Chroma | None,
    llm: BaseChatModel | None = None,
) -> str:
    """Generate a short ~2-line hint grounded strictly in uploaded notes."""
    if notes_store is None:
        raise ValueError("No hint is available because no study notes are uploaded.")

    query = f"{topic} {question_text}".strip()
    retrieval = retrieve_relevant_chunks(vector_store=notes_store, query=query)
    if not retrieval.is_relevant or not retrieval.documents:
        raise ValueError("No hint is available from your uploaded notes.")

    notes_context = format_context_for_prompt(retrieval.documents)
    model = llm or create_chat_model(temperature=0.1)
    messages = [
        SystemMessage(content=HINT_SYSTEM_PROMPT),
        HumanMessage(
            content=build_hint_user_prompt(question_text, topic, notes_context)
        ),
    ]

    try:
        raw_response = model.invoke(messages)
    except Exception as exc:
        raise PYQServiceError(
            "Unable to generate a hint from Gemini right now. Please try again."
        ) from exc

    hint = extract_response_text(raw_response).strip()
    if not hint or hint.upper().startswith("NO_HINT"):
        raise ValueError("No hint is available from your uploaded notes.")
    return hint


_ALLOWED_DIFFICULTIES = {
    "easy": "Easy",
    "medium": "Medium",
    "hard": "Hard",
}


def get_available_chapters(pyq_store: Chroma) -> list[str]:
    """Return sorted unique non-unknown chapter identifiers stored in pyq_questions."""
    records = get_stored_pyq_questions(pyq_store)
    chapters = {
        str(r["chapter"]).strip()
        for r in records
        if str(r.get("chapter", "")).strip().lower() not in {"", "unknown"}
    }
    return sorted(
        chapters,
        key=lambda ch: (0, int(ch), "") if ch.isdigit() else (1, 0, ch.lower()),
    )


def validate_chapter_practice_set(
    payload: dict[str, Any],
    selected_chapter: str,
) -> list[dict[str, Any]]:
    """Validate 5 chapter-locked practice questions with mixed marks and valid difficulty."""
    raw_questions = payload.get("questions")
    if not isinstance(raw_questions, list) or len(raw_questions) != 5:
        raise ValueError("Chapter practice set must contain exactly 5 questions.")

    expected_chapter = str(selected_chapter).strip().lower()
    validated: list[dict[str, Any]] = []
    seen_marks: set[int] = set()

    for index, item in enumerate(raw_questions, start=1):
        if not isinstance(item, dict):
            raise TypeError(f"Practice question {index} has an invalid format.")

        q_text = str(item.get("question", "")).strip()
        if not q_text:
            raise ValueError(f"Practice question {index} is missing question text.")

        raw_chapter = str(item.get("chapter", "")).strip().lower()
        if raw_chapter and raw_chapter != expected_chapter:
            raise ValueError(
                f"Practice question {index} belongs to chapter '{raw_chapter}', "
                f"expected '{selected_chapter}'."
            )

        topic = _clean_metadata_str(item.get("topic"))
        if topic == "unknown":
            raise ValueError(f"Practice question {index} is missing a topic.")

        marks = _clean_marks(item.get("marks"))
        if marks not in {5, 10}:
            raise ValueError(
                f"Practice question {index} must carry 5 or 10 marks, got '{marks}'."
            )
        seen_marks.add(int(marks))

        diff_key = str(item.get("difficulty", "")).strip().lower()
        if diff_key not in _ALLOWED_DIFFICULTIES:
            raise ValueError(
                f"Practice question {index} has invalid difficulty '{diff_key}'."
            )

        validated.append(
            {
                "question": q_text,
                "chapter": str(selected_chapter).strip(),
                "topic": topic,
                "marks": int(marks),
                "difficulty": _ALLOWED_DIFFICULTIES[diff_key],
            }
        )

    if seen_marks != {5, 10}:
        raise ValueError(
            "Chapter practice set must include a mix of 5-mark and 10-mark questions."
        )

    return validated


def generate_chapter_practice_set(
    notes_store: Chroma | None,
    pyq_store: Chroma | None,
    selected_chapter: str,
    llm: BaseChatModel | None = None,
    max_retries: int = 1,
) -> list[dict[str, Any]]:
    """Generate 5 practice questions strictly for the selected chapter."""
    chapter = str(selected_chapter).strip()
    if not chapter:
        raise ValueError("Please select a chapter before generating a practice set.")

    if pyq_store is None:
        raise ValueError("No PYQ questions are stored yet.")

    chapter_pyqs = [
        r
        for r in get_stored_pyq_questions(pyq_store)
        if str(r.get("chapter", "")).strip().lower() == chapter.lower()
    ]
    if not chapter_pyqs:
        raise ValueError(f"No PYQ questions found for Chapter {chapter}.")

    if notes_store is None:
        raise ValueError(
            "Supporting notes are unavailable. Upload notes PDFs before generating practice sets."
        )

    topic_terms = " ".join(
        dict.fromkeys(
            str(r["topic"])
            for r in chapter_pyqs
            if str(r.get("topic", "")).lower() != "unknown"
        )
    )
    sample_q_terms = " ".join(r["question"] for r in chapter_pyqs[:3])
    search_query = f"Chapter {chapter} {topic_terms} {sample_q_terms}".strip()

    retrieval = retrieve_relevant_chunks(vector_store=notes_store, query=search_query)
    if not retrieval.is_relevant or not retrieval.documents:
        raise ValueError(
            f"Supporting notes for Chapter {chapter} are unavailable in your uploaded notes."
        )

    pyq_context = "\n".join(
        f"- {r['question']} (Topic: {r['topic']}, Marks: {r['marks']})"
        for r in chapter_pyqs[:10]
    )
    notes_context = format_context_for_prompt(retrieval.documents)
    model = llm or create_chat_model(
        temperature=0.2,
        response_mime_type="application/json",
    )
    messages = [
        SystemMessage(content=CHAPTER_PRACTICE_SYSTEM_PROMPT),
        HumanMessage(
            content=build_chapter_practice_user_prompt(
                chapter=chapter,
                pyq_context=pyq_context,
                notes_context=notes_context,
            )
        ),
    ]

    last_error: Exception | None = None
    for _ in range(max_retries + 1):
        try:
            raw_response = model.invoke(messages)
        except Exception as exc:
            raise PYQServiceError(
                "Unable to generate the chapter practice set from Gemini right now."
            ) from exc

        try:
            payload = extract_json_object(extract_response_text(raw_response))
        except (ValueError, TypeError) as exc:
            last_error = exc
            continue

        if payload.get("insufficient_context"):
            raise ValueError(
                str(
                    payload.get(
                        "reason",
                        f"Insufficient notes and PYQ context for Chapter {chapter}.",
                    )
                ).strip()
            )

        try:
            return validate_chapter_practice_set(payload, selected_chapter=chapter)
        except (ValueError, TypeError) as exc:
            last_error = exc

    raise PYQServiceError(
        "Chapter practice generation returned an invalid format. Please try again."
    ) from last_error
