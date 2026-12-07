"""Batched 10-bullet PDF summarization service."""

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from prompts.summary_prompt import (
    BATCH_SUMMARY_SYSTEM_PROMPT,
    FINAL_SUMMARY_SYSTEM_PROMPT,
    build_batch_summary_prompt,
    build_final_summary_prompt,
)
from services.chat_service import create_chat_model, extract_response_text
from services.retrieval_service import format_context_for_prompt
from services.vector_store import get_documents_for_pdf
from utils.validation import extract_json_object, validate_summary_bullets


class SummaryServiceError(RuntimeError):
    """Raised when Gemini fails or returns invalid summary output."""


def _batch_documents(
    docs: list[Document],
    max_chars_per_batch: int = 12000,
) -> list[list[Document]]:
    """Group ordered PDF chunks into character-bounded batches."""
    batches: list[list[Document]] = []
    current_batch: list[Document] = []
    current_chars = 0

    for doc in docs:
        chunk_len = len(doc.page_content)
        if current_batch and current_chars + chunk_len > max_chars_per_batch:
            batches.append(current_batch)
            current_batch = []
            current_chars = 0
        current_batch.append(doc)
        current_chars += chunk_len

    if current_batch:
        batches.append(current_batch)
    return batches


def _summarize_batch(
    filename: str,
    batch_docs: list[Document],
    model: BaseChatModel,
) -> list[str]:
    """Summarize a single batch of PDF chunks into key points."""
    batch_text = format_context_for_prompt(batch_docs)
    messages = [
        SystemMessage(content=BATCH_SUMMARY_SYSTEM_PROMPT),
        HumanMessage(content=build_batch_summary_prompt(filename, batch_text)),
    ]
    raw_response = model.invoke(messages)
    payload = extract_json_object(extract_response_text(raw_response))
    points = payload.get("key_points")
    if not isinstance(points, list) or not points:
        raise SummaryServiceError("Intermediate batch summary was empty or invalid.")
    return [str(point).strip() for point in points if str(point).strip()]


def summarize_pdf(
    vector_store: Chroma,
    selected_source: str,
    llm: BaseChatModel | None = None,
    max_chars_per_batch: int = 12000,
) -> list[str]:
    """Summarize all chunks of a selected PDF into exactly 10 simple bullet points."""
    if not selected_source or not selected_source.strip():
        raise ValueError("Please select an uploaded PDF to summarize.")

    docs = get_documents_for_pdf(vector_store, selected_source)
    if not docs:
        raise ValueError(f"No stored notes found for '{selected_source}'.")

    model = llm or create_chat_model(
        temperature=0.1,
        response_mime_type="application/json",
    )
    batches = _batch_documents(docs, max_chars_per_batch=max_chars_per_batch)

    try:
        if len(batches) == 1:
            combined_content = format_context_for_prompt(batches[0])
        else:
            all_points: list[str] = []
            for batch in batches:
                all_points.extend(_summarize_batch(selected_source, batch, model))
            combined_content = "\n".join(f"- {point}" for point in all_points)

        final_messages = [
            SystemMessage(content=FINAL_SUMMARY_SYSTEM_PROMPT),
            HumanMessage(
                content=build_final_summary_prompt(selected_source, combined_content)
            ),
        ]
        final_response = model.invoke(final_messages)
        payload = extract_json_object(extract_response_text(final_response))
        return validate_summary_bullets(payload)
    except (ValueError, TypeError) as exc:
        raise SummaryServiceError(
            "Unable to format the PDF summary into 10 valid bullet points. Please try again."
        ) from exc
    except SummaryServiceError:
        raise
    except Exception as exc:
        raise SummaryServiceError(
            "Unable to summarize this PDF with Gemini right now. Please try again."
        ) from exc
