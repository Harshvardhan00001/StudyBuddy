"""Application configuration and constants for Study Buddy."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# Model identifiers (approved replacements for retired 2026 endpoints).
# Override via .env only if you intentionally migrate models and rebuild ChromaDB.
GEMINI_LLM_MODEL: str = os.getenv("GEMINI_LLM_MODEL", "gemini-3.6-flash")
GEMINI_EMBEDDING_MODEL: str = os.getenv(
    "GEMINI_EMBEDDING_MODEL", "gemini-embedding-001"
)

# Document chunking parameters (PRD Section 5 - Feature 2)
CHUNK_SIZE: int = 800
CHUNK_OVERLAP: int = 100

# ChromaDB local persistence configuration (PRD Section 5 - Feature 4)
CHROMA_COLLECTION_NAME: str = "study_buddy_notes"
PYQ_COLLECTION_NAME: str = "pyq_questions"
CHROMA_PERSIST_DIR: str = "./chroma_db"
UPLOADS_DIR: str = "./uploads"

# Retrieval configuration (PRD Section 5 - Feature 5)
RETRIEVAL_K: int = 5
RETRIEVAL_FETCH_K: int = 20
RELEVANCE_SCORE_THRESHOLD: float = 0.35

# Upload and chat session limits (PRD Section 5)
MAX_UPLOAD_FILES: int = 3
MAX_PDF_SIZE_MB: int = 25
MAX_CHAT_HISTORY: int = 10

# Standard strict fallback message when notes do not contain the answer
NOT_FOUND_MESSAGE: str = "Not found in your notes. Please upload the correct notes."

_PLACEHOLDER_KEYS = {"", "your_google_api_key", "your_key_here"}


def is_api_key_configured() -> bool:
    """Return True if a non-placeholder GOOGLE_API_KEY is present in the environment."""
    raw_key = os.getenv("GOOGLE_API_KEY", "").strip()
    return raw_key not in _PLACEHOLDER_KEYS


def get_google_api_key() -> str:
    """Return the configured GOOGLE_API_KEY or raise a safe ValueError if missing."""
    raw_key = os.getenv("GOOGLE_API_KEY", "").strip()
    if raw_key in _PLACEHOLDER_KEYS:
        raise ValueError(
            "GOOGLE_API_KEY is not configured. Set a valid key in your .env file."
        )
    return raw_key
