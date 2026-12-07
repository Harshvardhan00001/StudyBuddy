"""Google Gemini embedding creation service."""

from langchain_google_genai import GoogleGenerativeAIEmbeddings

from config.settings import GEMINI_EMBEDDING_MODEL, get_google_api_key


class EmbeddingServiceError(RuntimeError):
    """Raised when embedding generation fails."""


def create_embedding_model(
    api_key: str | None = None,
    model_name: str = GEMINI_EMBEDDING_MODEL,
) -> GoogleGenerativeAIEmbeddings:
    """Instantiate the configured Google Gemini embedding model."""
    resolved_key = api_key or get_google_api_key()
    return GoogleGenerativeAIEmbeddings(
        model=model_name,
        api_key=resolved_key,
    )
