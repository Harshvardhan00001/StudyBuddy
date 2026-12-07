"""Google Gemini embedding creation and vector validation service."""

from langchain_core.embeddings import Embeddings
from langchain_google_genai import GoogleGenerativeAIEmbeddings

from config.settings import GEMINI_EMBEDDING_MODEL, get_google_api_key


class EmbeddingServiceError(RuntimeError):
    """Raised when embedding generation fails or returns invalid vectors."""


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


def _validate_vector(vector: list[float], expected_dim: int | None = None) -> int:
    """Ensure an embedding vector is non-empty, numeric, and consistent in dimension."""
    if not vector or not isinstance(vector, list):
        raise EmbeddingServiceError("Embedding API returned an empty vector.")

    if not all(isinstance(val, (int, float)) for val in vector):
        raise EmbeddingServiceError("Embedding vector contains non-numeric values.")

    dim = len(vector)
    if expected_dim is not None and dim != expected_dim:
        raise EmbeddingServiceError(
            f"Inconsistent embedding dimension: expected {expected_dim}, got {dim}."
        )
    return dim


def embed_texts(
    texts: list[str],
    embedding_model: Embeddings | None = None,
) -> list[list[float]]:
    """Generate and validate numerical embedding vectors for a list of text chunks."""
    if not texts:
        return []

    model = embedding_model or create_embedding_model()
    try:
        vectors = model.embed_documents(texts)
    except Exception as exc:
        raise EmbeddingServiceError(
            "Unable to generate embeddings right now. Please check your API key and network."
        ) from exc

    if len(vectors) != len(texts):
        raise EmbeddingServiceError(
            f"Expected {len(texts)} embeddings, received {len(vectors)}."
        )

    expected_dim: int | None = None
    for vector in vectors:
        expected_dim = _validate_vector(vector, expected_dim)

    return vectors


def embed_query_text(
    query: str,
    embedding_model: Embeddings | None = None,
) -> list[float]:
    """Generate and validate an embedding vector for a single search query."""
    if not query or not query.strip():
        raise ValueError("Query text cannot be empty.")

    model = embedding_model or create_embedding_model()
    try:
        vector = model.embed_query(query)
    except Exception as exc:
        raise EmbeddingServiceError(
            "Unable to embed your question right now. Please check your API key and network."
        ) from exc

    _validate_vector(vector)
    return vector
