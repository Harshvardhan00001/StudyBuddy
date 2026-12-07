"""Structured 5-question MCQ quiz generation and validation service."""

from typing import Any

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from prompts.quiz_prompt import QUIZ_SYSTEM_PROMPT, build_quiz_user_prompt
from services.chat_service import create_chat_model, extract_response_text
from services.retrieval_service import format_context_for_prompt
from services.vector_store import get_all_documents, get_documents_for_pdf
from utils.validation import extract_json_object, validate_quiz_payload

_MIN_QUIZ_CONTENT_CHARS = 150


class QuizServiceError(RuntimeError):
    """Raised when Gemini fails or returns invalid quiz output."""


def _select_quiz_chunks(docs: list[Document], max_chunks: int = 12) -> list[Document]:
    """Select evenly spaced chunks across the notes for balanced quiz coverage."""
    if len(docs) <= max_chunks:
        return docs

    step = len(docs) / max_chunks
    return [docs[int(i * step)] for i in range(max_chunks)]


def generate_quiz(
    vector_store: Chroma,
    selected_source: str | None = None,
    llm: BaseChatModel | None = None,
    max_retries: int = 1,
) -> list[dict[str, Any]]:
    """Generate and validate a 5-question MCQ quiz strictly from uploaded notes."""
    docs = (
        get_documents_for_pdf(vector_store, selected_source)
        if selected_source
        else get_all_documents(vector_store)
    )
    if not docs:
        raise ValueError("Please upload PDF notes before generating a quiz.")

    total_chars = sum(len(doc.page_content.strip()) for doc in docs)
    if total_chars < _MIN_QUIZ_CONTENT_CHARS:
        raise ValueError(
            "Your notes do not contain enough information to generate a reliable 5-question quiz."
        )

    sampled_docs = _select_quiz_chunks(docs)
    allowed_sources = {
        (str(doc.metadata.get("source", "")).strip(), int(doc.metadata.get("page", 0)))
        for doc in sampled_docs
        if doc.metadata.get("source") and doc.metadata.get("page") is not None
    }
    context = format_context_for_prompt(sampled_docs)
    model = llm or create_chat_model(
        temperature=0.2,
        response_mime_type="application/json",
    )
    messages = [
        SystemMessage(content=QUIZ_SYSTEM_PROMPT),
        HumanMessage(content=build_quiz_user_prompt(context)),
    ]

    last_error: Exception | None = None
    for _ in range(max_retries + 1):
        try:
            raw_response = model.invoke(messages)
        except Exception as exc:
            raise QuizServiceError(
                "Unable to generate a quiz from Gemini right now. Please try again."
            ) from exc

        raw_text = extract_response_text(raw_response)
        try:
            payload = extract_json_object(raw_text)
        except (ValueError, TypeError) as exc:
            last_error = exc
            continue

        if payload.get("insufficient_context"):
            raise ValueError(
                str(
                    payload.get(
                        "reason",
                        "Your notes do not contain enough information to generate a reliable quiz.",
                    )
                )
            )

        try:
            return validate_quiz_payload(payload, allowed_sources)
        except (ValueError, TypeError) as exc:
            last_error = exc

    raise QuizServiceError(
        "Quiz generation returned an invalid format. Please try again."
    ) from last_error
