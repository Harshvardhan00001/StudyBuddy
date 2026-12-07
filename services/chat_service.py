"""RAG question-answering service backed by ChromaDB and Google Gemini."""

from typing import Any

from langchain_chroma import Chroma
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from config.settings import GEMINI_LLM_MODEL, NOT_FOUND_MESSAGE, get_google_api_key
from prompts.chat_prompt import CHAT_SYSTEM_PROMPT, build_chat_user_prompt
from services.retrieval_service import (
    format_context_for_prompt,
    retrieve_relevant_chunks,
)
from utils.text_utils import sanitize_question
from utils.validation import parse_and_validate_chat_response


class ChatServiceError(RuntimeError):
    """Raised when the Gemini chat API fails."""


def create_chat_model(
    api_key: str | None = None,
    model_name: str = GEMINI_LLM_MODEL,
    temperature: float = 0.0,
    response_mime_type: str | None = None,
) -> ChatGoogleGenerativeAI:
    """Instantiate the configured Google Gemini chat model."""
    resolved_key = api_key or get_google_api_key()
    kwargs: dict[str, Any] = {
        "model": model_name,
        "api_key": resolved_key,
        "temperature": temperature,
    }
    if response_mime_type:
        kwargs["response_mime_type"] = response_mime_type
    return ChatGoogleGenerativeAI(**kwargs)


def extract_response_text(response: Any) -> str:
    """Normalize LangChain message content (string or content blocks) to text."""
    content = getattr(response, "content", response)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and "text" in item:
                parts.append(str(item["text"]))
        return "\n".join(parts)
    return str(content)


def answer_question(
    question: str,
    vector_store: Chroma,
    selected_source: str | None = None,
    llm: BaseChatModel | None = None,
) -> dict[str, Any]:
    """Answer a student's question strictly from retrieved ChromaDB note chunks."""
    cleaned_question = sanitize_question(question)
    retrieval = retrieve_relevant_chunks(
        vector_store=vector_store,
        query=cleaned_question,
        selected_source=selected_source,
    )

    if not retrieval.is_relevant or not retrieval.documents:
        return {
            "answer": NOT_FOUND_MESSAGE,
            "sources": [],
            "found": False,
        }

    context = format_context_for_prompt(retrieval.documents)
    model = llm or create_chat_model(temperature=0.0)
    messages = [
        SystemMessage(content=CHAT_SYSTEM_PROMPT),
        HumanMessage(content=build_chat_user_prompt(context, cleaned_question)),
    ]

    try:
        raw_response = model.invoke(messages)
    except Exception as exc:
        raise ChatServiceError(
            "Unable to generate an answer from Gemini right now. Please try again."
        ) from exc

    raw_text = extract_response_text(raw_response)
    answer_text, verified_sources = parse_and_validate_chat_response(
        raw_answer=raw_text,
        retrieved_docs=retrieval.documents,
    )
    return {
        "answer": answer_text,
        "sources": verified_sources,
        "found": bool(verified_sources),
    }
