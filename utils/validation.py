"""Output validation helpers for chat answers, citations, quizzes, and summaries."""

import json
import re
from typing import Any

from langchain_core.documents import Document

from config.settings import NOT_FOUND_MESSAGE

_USED_SOURCES_PATTERN = re.compile(
    r"\n*USED_SOURCES:\s*\[?([^\]\n]*)\]?\s*$",
    re.IGNORECASE,
)


def is_not_found_response(answer: str) -> bool:
    """Return True if the model output indicates the answer is missing from notes."""
    normalized = answer.strip().lower()
    if not normalized:
        return True
    return normalized.startswith("not found in your notes")


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object from raw LLM text, stripping optional markdown fences."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)

    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise TypeError("Expected a JSON object from the model response.")
    return parsed


def _deduplicate_sources(docs: list[Document]) -> list[dict[str, Any]]:
    """Extract unique (source, page) pairs preserving document order."""
    seen: set[tuple[str, int]] = set()
    sources: list[dict[str, Any]] = []
    for doc in docs:
        source = str(doc.metadata.get("source", "")).strip()
        page_raw = doc.metadata.get("page")
        if not source or page_raw is None:
            continue
        page = int(page_raw)
        key = (source, page)
        if key not in seen:
            seen.add(key)
            sources.append({"source": source, "page": page})
    return sources


def parse_and_validate_chat_response(
    raw_answer: str,
    retrieved_docs: list[Document],
) -> tuple[str, list[dict[str, Any]]]:
    """Validate a chatbot answer and filter citations strictly to retrieved docs."""
    if not retrieved_docs:
        return NOT_FOUND_MESSAGE, []

    match = _USED_SOURCES_PATTERN.search(raw_answer)
    answer_body = _USED_SOURCES_PATTERN.sub("", raw_answer).strip()

    if is_not_found_response(answer_body):
        return NOT_FOUND_MESSAGE, []

    selected_docs: list[Document] = []
    if match:
        indices = re.findall(r"\d+", match.group(1))
        for idx_str in indices:
            idx = int(idx_str) - 1
            if 0 <= idx < len(retrieved_docs):
                selected_docs.append(retrieved_docs[idx])

    # Fall back to retrieved docs only if the answer is grounded and tag was omitted.
    verified_sources = _deduplicate_sources(selected_docs or retrieved_docs)
    if not verified_sources:
        return NOT_FOUND_MESSAGE, []

    return answer_body, verified_sources


def validate_quiz_payload(
    payload: dict[str, Any],
    allowed_sources: set[tuple[str, int]],
) -> list[dict[str, Any]]:
    """Validate a 5-question MCQ quiz payload and its source metadata."""
    if payload.get("insufficient_context"):
        reason = str(
            payload.get(
                "reason",
                "Your notes do not contain enough information to generate a 5-question quiz.",
            )
        ).strip()
        raise ValueError(reason)

    questions = payload.get("questions")
    if not isinstance(questions, list) or len(questions) != 5:
        raise ValueError("Quiz output must contain exactly 5 questions.")

    validated: list[dict[str, Any]] = []
    expected_keys = ("A", "B", "C", "D")
    allowed_filenames = {src for src, _ in allowed_sources}

    for index, item in enumerate(questions, start=1):
        if not isinstance(item, dict):
            raise TypeError(f"Question {index} has an invalid format.")

        q_text = str(item.get("question", "")).strip()
        options = item.get("options")
        correct = str(item.get("correct_answer", "")).strip().upper()
        explanation = str(item.get("explanation", "")).strip()
        source = str(item.get("source", "")).strip()
        page_raw = item.get("page")

        if not q_text or not explanation:
            raise ValueError(
                f"Question {index} is missing question text or explanation."
            )
        if not isinstance(options, dict) or any(
            not str(options.get(k, "")).strip() for k in expected_keys
        ):
            raise ValueError(f"Question {index} must have 4 non-empty options (A-D).")
        if correct not in expected_keys:
            raise ValueError(
                f"Question {index} has an invalid correct_answer '{correct}'."
            )

        try:
            page = int(page_raw)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Question {index} has an invalid page number.") from exc

        if (source, page) not in allowed_sources:
            if source in allowed_filenames:
                matching_pages = sorted(p for s, p in allowed_sources if s == source)
                page = matching_pages[0]
            else:
                raise ValueError(
                    f"Question {index} cites an unverified source '{source}'."
                )

        validated.append(
            {
                "question": q_text,
                "options": {k: str(options[k]).strip() for k in expected_keys},
                "correct_answer": correct,
                "explanation": explanation,
                "source": source,
                "page": page,
            }
        )

    return validated


def validate_summary_bullets(payload: dict[str, Any]) -> list[str]:
    """Validate that a summary payload contains exactly 10 non-empty bullet points."""
    bullets = payload.get("bullets")
    if not isinstance(bullets, list):
        raise TypeError("Summary output must contain a 'bullets' list.")

    cleaned = [str(b).strip().lstrip("-•* ").strip() for b in bullets if str(b).strip()]
    if len(cleaned) != 10:
        raise ValueError(
            f"Summary must contain exactly 10 bullets, got {len(cleaned)}."
        )
    return cleaned
