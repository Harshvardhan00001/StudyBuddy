"""Configuration package for Study Buddy."""

from config.settings import (
    CHROMA_COLLECTION_NAME,
    CHROMA_PERSIST_DIR,
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    GEMINI_EMBEDDING_MODEL,
    GEMINI_LLM_MODEL,
    MAX_CHAT_HISTORY,
    MAX_PDF_SIZE_MB,
    MAX_UPLOAD_FILES,
    NOT_FOUND_MESSAGE,
    PYQ_COLLECTION_NAME,
    RELEVANCE_SCORE_THRESHOLD,
    RETRIEVAL_FETCH_K,
    RETRIEVAL_K,
    get_google_api_key,
    is_api_key_configured,
)

__all__ = [
    "CHROMA_COLLECTION_NAME",
    "CHROMA_PERSIST_DIR",
    "CHUNK_OVERLAP",
    "CHUNK_SIZE",
    "GEMINI_EMBEDDING_MODEL",
    "GEMINI_LLM_MODEL",
    "MAX_CHAT_HISTORY",
    "MAX_PDF_SIZE_MB",
    "MAX_UPLOAD_FILES",
    "NOT_FOUND_MESSAGE",
    "PYQ_COLLECTION_NAME",
    "RELEVANCE_SCORE_THRESHOLD",
    "RETRIEVAL_FETCH_K",
    "RETRIEVAL_K",
    "get_google_api_key",
    "is_api_key_configured",
]
