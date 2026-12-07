"""Phase 1 tests for configuration, secret safety, and setup verification."""

from types import SimpleNamespace

import pytest

from config import settings
from utils.verify_setup import (
    check_core_imports,
    check_python_version,
    verify_gemini_connection,
)


def test_settings_constants_match_prd() -> None:
    """Verify PRD-defined constants and approved model defaults."""
    assert settings.CHUNK_SIZE == 800
    assert settings.CHUNK_OVERLAP == 100
    assert settings.CHROMA_COLLECTION_NAME == "study_buddy_notes"
    assert settings.CHROMA_PERSIST_DIR == "./chroma_db"
    assert settings.MAX_UPLOAD_FILES == 3
    assert settings.MAX_CHAT_HISTORY == 10
    assert settings.RETRIEVAL_K == 5
    assert settings.RETRIEVAL_FETCH_K == 20
    assert settings.GEMINI_EMBEDDING_MODEL == "gemini-embedding-001"
    assert "flash" in settings.GEMINI_LLM_MODEL.lower()


@pytest.mark.parametrize(
    "bad_value", ["", "   ", "your_google_api_key", "your_key_here"]
)
def test_placeholder_api_key_rejected(
    monkeypatch: pytest.MonkeyPatch, bad_value: str
) -> None:
    """Ensure missing or placeholder API keys are rejected safely."""
    monkeypatch.setenv("GOOGLE_API_KEY", bad_value)
    assert settings.is_api_key_configured() is False

    with pytest.raises(ValueError, match="GOOGLE_API_KEY is not configured"):
        settings.get_google_api_key()


def test_verify_gemini_connection_with_mock_client() -> None:
    """Verify model availability detection using a mocked Gemini client."""
    assert check_python_version() is True
    assert check_core_imports() == []

    fake_models = [
        SimpleNamespace(name=f"models/{settings.GEMINI_LLM_MODEL}"),
        SimpleNamespace(name=f"models/{settings.GEMINI_EMBEDDING_MODEL}"),
    ]
    fake_client = SimpleNamespace(models=SimpleNamespace(list=lambda: fake_models))

    result = verify_gemini_connection(client=fake_client)
    assert result.api_connected is True
    assert result.llm_model_available is True
    assert result.embedding_model_available is True
