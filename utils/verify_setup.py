"""Phase 1 verification script for environment, imports, and Gemini API connectivity."""

import importlib
import sys
from dataclasses import dataclass

from google import genai
from google.genai import errors

from config.settings import (
    GEMINI_EMBEDDING_MODEL,
    GEMINI_LLM_MODEL,
    get_google_api_key,
    is_api_key_configured,
)

REQUIRED_MODULES = (
    "fastapi",
    "uvicorn",
    "langchain",
    "langchain_core",
    "langchain_text_splitters",
    "langchain_google_genai",
    "langchain_chroma",
    "chromadb",
    "pypdf",
    "dotenv",
    "google.genai",
)


@dataclass(frozen=True)
class VerificationResult:
    """Structured result for Phase 1 environment and API verification."""

    python_ok: bool
    missing_modules: list[str]
    api_key_configured: bool
    api_connected: bool
    llm_model_available: bool
    embedding_model_available: bool
    available_flash_models: list[str]
    available_embedding_models: list[str]
    message: str


def check_python_version(min_version: tuple[int, int] = (3, 10)) -> bool:
    """Return True when the active Python interpreter meets the minimum version."""
    return sys.version_info[:2] >= min_version


def check_core_imports() -> list[str]:
    """Return a list of required module names that fail to import."""
    missing: list[str] = []
    for module_name in REQUIRED_MODULES:
        try:
            importlib.import_module(module_name)
        except ImportError:
            missing.append(module_name)
    return missing


def _normalize_model_name(name: str) -> str:
    """Strip the leading 'models/' prefix if present."""
    return name.removeprefix("models/")


def verify_gemini_connection(client: genai.Client | None = None) -> VerificationResult:
    """Verify Python runtime, package imports, API key, and Gemini model availability."""
    python_ok = check_python_version()
    missing_modules = check_core_imports()
    api_key_configured = is_api_key_configured()

    if not python_ok or missing_modules:
        return VerificationResult(
            python_ok=python_ok,
            missing_modules=missing_modules,
            api_key_configured=api_key_configured,
            api_connected=False,
            llm_model_available=False,
            embedding_model_available=False,
            available_flash_models=[],
            available_embedding_models=[],
            message="Environment check failed due to Python version or missing packages.",
        )

    if client is None and not api_key_configured:
        return VerificationResult(
            python_ok=True,
            missing_modules=[],
            api_key_configured=False,
            api_connected=False,
            llm_model_available=False,
            embedding_model_available=False,
            available_flash_models=[],
            available_embedding_models=[],
            message="Local environment ready. Add your GOOGLE_API_KEY to .env to verify API access.",
        )

    try:
        active_client = client or genai.Client(api_key=get_google_api_key())
        model_names = [
            _normalize_model_name(m.name)
            for m in active_client.models.list()
            if getattr(m, "name", None)
        ]
    except (errors.APIError, OSError, ValueError):
        return VerificationResult(
            python_ok=True,
            missing_modules=[],
            api_key_configured=True,
            api_connected=False,
            llm_model_available=False,
            embedding_model_available=False,
            available_flash_models=[],
            available_embedding_models=[],
            message="Unable to connect to the Gemini API. Verify your GOOGLE_API_KEY and network connection.",
        )

    flash_models = [name for name in model_names if "flash" in name.lower()]
    embedding_models = [name for name in model_names if "embedding" in name.lower()]

    return VerificationResult(
        python_ok=True,
        missing_modules=[],
        api_key_configured=True,
        api_connected=True,
        llm_model_available=_normalize_model_name(GEMINI_LLM_MODEL) in model_names,
        embedding_model_available=_normalize_model_name(GEMINI_EMBEDDING_MODEL)
        in model_names,
        available_flash_models=flash_models[:10],
        available_embedding_models=embedding_models[:10],
        message="Gemini API connection verified.",
    )


def main() -> int:
    """Run Phase 1 verification and print a safe human-readable summary."""
    result = verify_gemini_connection()
    print(f"Python >= 3.10: {result.python_ok}")
    print(f"Missing modules: {result.missing_modules or 'None'}")
    print(f"API key configured: {result.api_key_configured}")
    print(f"API connected: {result.api_connected}")

    if result.api_connected:
        print(
            f"Configured LLM ({GEMINI_LLM_MODEL}) available: {result.llm_model_available}"
        )
        print(
            f"Configured Embedding ({GEMINI_EMBEDDING_MODEL}) available: "
            f"{result.embedding_model_available}"
        )
        print(f"Sample Flash models: {result.available_flash_models}")
        print(f"Sample Embedding models: {result.available_embedding_models}")

    print(f"Status: {result.message}")
    return 0 if result.python_ok and not result.missing_modules else 1


if __name__ == "__main__":
    raise SystemExit(main())
