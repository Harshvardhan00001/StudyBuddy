"""FastAPI backend wrapper exposing Study Buddy services for the Next.js frontend."""

import os
from functools import lru_cache
from typing import Annotated, Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from config.settings import (
    MAX_CHAT_HISTORY,
    MAX_PDF_SIZE_MB,
    MAX_UPLOAD_FILES,
    UPLOADS_DIR,
    is_api_key_configured,
)
from services.chat_service import ChatServiceError, answer_question
from services.embedding_service import EmbeddingServiceError
from services.pdf_service import process_pdf
from services.pyq_service import (
    PYQServiceError,
    analyze_important_topics,
    generate_chapter_practice_set,
    generate_question_hint,
    generate_similar_questions,
    get_available_chapters,
    get_indexed_pyq_files,
    get_pyq_vector_store,
    get_stored_pyq_questions,
    process_and_store_pyq,
)
from services.quiz_service import QuizServiceError, generate_quiz
from services.summary_service import SummaryServiceError, summarize_pdf
from services.vector_store import (
    VectorStoreError,
    add_processed_pdf,
    delete_all_pdfs,
    delete_pdf,
    get_indexed_documents,
    get_vector_store,
)
from utils.file_utils import (
    resolve_upload_path,
    save_uploaded_pdf,
    validate_upload_batch,
)


class ChatRequest(BaseModel):
    """Request payload for grounded Q&A."""

    question: str = Field(..., min_length=1)
    selected_source: str | None = None


class QuizRequest(BaseModel):
    """Request payload for 5-question MCQ quiz generation."""

    selected_source: str | None = None


class SummaryRequest(BaseModel):
    """Request payload for 10-bullet PDF summarization."""

    selected_source: str = Field(..., min_length=1)


class SimilarQuestionsRequest(BaseModel):
    """Request payload for generating similar exam questions."""

    selected_pyq: dict[str, Any] | None = None
    manual_topic: str = ""


class HintRequest(BaseModel):
    """Request payload for generating a 2-line study hint."""

    question_text: str = Field(..., min_length=1)
    topic: str = ""


class ChapterPracticeRequest(BaseModel):
    """Request payload for generating a 5-question chapter practice set."""

    selected_chapter: str = Field(..., min_length=1)


def _allowed_origins() -> list[str]:
    """Read comma-separated CORS origins from env with sensible local defaults."""
    raw = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    )
    origins = [origin.strip() for origin in raw.split(",") if origin.strip()]
    return origins or ["http://localhost:3000"]


app = FastAPI(
    title="Study Buddy API",
    description="REST API wrapping Study Buddy's LangChain, ChromaDB, and Gemini services.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@lru_cache(maxsize=1)
def _cached_notes_store() -> Any:
    """Open and cache the persistent notes ChromaDB store."""
    return get_vector_store()


@lru_cache(maxsize=1)
def _cached_pyq_store() -> Any:
    """Open and cache the persistent PYQ ChromaDB collection."""
    return get_pyq_vector_store()


def _require_notes_store() -> Any:
    """Return the notes vector store or raise 400 if API key is missing."""
    if not is_api_key_configured():
        raise HTTPException(
            status_code=400,
            detail="Add your GOOGLE_API_KEY to .env before processing PDFs or asking questions.",
        )
    try:
        return _cached_notes_store()
    except (EmbeddingServiceError, VectorStoreError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


def _require_pyq_store() -> Any:
    """Return the PYQ vector store or raise 400 if API key is missing."""
    if not is_api_key_configured():
        raise HTTPException(
            status_code=400,
            detail="Add your GOOGLE_API_KEY to .env before using PYQ features.",
        )
    try:
        return _cached_pyq_store()
    except (EmbeddingServiceError, VectorStoreError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


def _handle_service_error(exc: Exception) -> HTTPException:
    """Map domain validation and upstream AI/store errors to HTTP status codes."""
    if isinstance(exc, ValueError):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=502, detail=str(exc))


@app.get("/api/health")
def health_check() -> dict[str, Any]:
    """Report backend readiness, API key configuration, and app limits."""
    return {
        "status": "ok",
        "api_key_configured": is_api_key_configured(),
        "max_upload_files": MAX_UPLOAD_FILES,
        "max_pdf_size_mb": MAX_PDF_SIZE_MB,
        "max_chat_history": MAX_CHAT_HISTORY,
    }


@app.get("/api/dashboard")
def get_dashboard() -> dict[str, Any]:
    """Return combined notes and PYQ summary metadata for the dashboard."""
    configured = is_api_key_configured()
    if not configured:
        return {
            "api_key_configured": False,
            "documents": [],
            "pyq_files": [],
            "pyq_questions": [],
        }

    notes_store = _require_notes_store()
    pyq_store = _require_pyq_store()
    try:
        return {
            "api_key_configured": True,
            "documents": get_indexed_documents(notes_store),
            "pyq_files": get_indexed_pyq_files(pyq_store),
            "pyq_questions": get_stored_pyq_questions(pyq_store),
        }
    except VectorStoreError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/notes")
def list_notes() -> dict[str, Any]:
    """List all indexed PDF documents in ChromaDB."""
    if not is_api_key_configured():
        return {"api_key_configured": False, "documents": []}
    notes_store = _require_notes_store()
    try:
        return {
            "api_key_configured": True,
            "documents": get_indexed_documents(notes_store),
        }
    except VectorStoreError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/notes/upload")
async def upload_notes(files: Annotated[list[UploadFile], File(...)]) -> dict[str, Any]:
    """Validate, extract, embed, and store up to MAX_UPLOAD_FILES PDFs."""
    try:
        validate_upload_batch(files, max_files=MAX_UPLOAD_FILES)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    notes_store = _require_notes_store()
    notices: list[dict[str, str]] = []

    for uploaded_file in files:
        filename = uploaded_file.filename or "uploaded.pdf"
        try:
            file_bytes = await uploaded_file.read()
            processed = process_pdf(filename, file_bytes)
            result = add_processed_pdf(notes_store, processed)
            if result["status"] == "duplicate":
                upload_path = resolve_upload_path(
                    processed.filename, uploads_dir=UPLOADS_DIR
                )
                if not upload_path.exists():
                    save_uploaded_pdf(
                        processed.filename, file_bytes, uploads_dir=UPLOADS_DIR
                    )
                notices.append(
                    {
                        "level": "info",
                        "message": (
                            f"{processed.filename} ({processed.page_count} pages) "
                            "is already indexed — reused existing notes."
                        ),
                    }
                )
            else:
                try:
                    save_uploaded_pdf(
                        processed.filename, file_bytes, uploads_dir=UPLOADS_DIR
                    )
                except OSError:
                    try:
                        delete_pdf(
                            notes_store,
                            processed.filename,
                            uploads_dir=UPLOADS_DIR,
                        )
                    except (ValueError, VectorStoreError):
                        pass
                    notices.append(
                        {
                            "level": "error",
                            "message": f"Could not save '{processed.filename}' to disk.",
                        }
                    )
                    continue

                notices.append(
                    {
                        "level": "success",
                        "message": (
                            f"Indexed {processed.filename} "
                            f"({processed.page_count} pages, {result['chunk_count']} chunks)."
                        ),
                    }
                )
        except (ValueError, EmbeddingServiceError, VectorStoreError) as exc:
            notices.append({"level": "error", "message": str(exc)})

    try:
        documents = get_indexed_documents(notes_store)
    except VectorStoreError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return {"notices": notices, "documents": documents}


@app.delete("/api/notes/{filename:path}")
def remove_note(filename: str) -> dict[str, Any]:
    """Delete a single PDF from ChromaDB and local uploads."""
    notes_store = _require_notes_store()
    try:
        delete_pdf(notes_store, filename, uploads_dir=UPLOADS_DIR)
        documents = get_indexed_documents(notes_store)
    except (ValueError, VectorStoreError) as exc:
        raise _handle_service_error(exc) from exc

    return {
        "message": f"{filename} deleted successfully.",
        "documents": documents,
    }


@app.delete("/api/notes")
def remove_all_notes() -> dict[str, Any]:
    """Delete all uploaded PDFs from ChromaDB and local uploads."""
    notes_store = _require_notes_store()
    try:
        delete_all_pdfs(notes_store, uploads_dir=UPLOADS_DIR)
    except (ValueError, VectorStoreError) as exc:
        raise _handle_service_error(exc) from exc

    return {
        "message": "All PDFs deleted successfully.",
        "documents": [],
    }


@app.post("/api/chat")
def chat_with_notes(payload: ChatRequest) -> dict[str, Any]:
    """Answer a question strictly from retrieved note chunks with citations."""
    notes_store = _require_notes_store()
    try:
        return answer_question(
            question=payload.question,
            vector_store=notes_store,
            selected_source=payload.selected_source or None,
        )
    except (
        ValueError,
        EmbeddingServiceError,
        VectorStoreError,
        ChatServiceError,
    ) as exc:
        raise _handle_service_error(exc) from exc


@app.post("/api/quiz")
def create_quiz(payload: QuizRequest) -> dict[str, Any]:
    """Generate a 5-question multiple-choice quiz grounded in uploaded notes."""
    notes_store = _require_notes_store()
    try:
        questions = generate_quiz(
            vector_store=notes_store,
            selected_source=payload.selected_source or None,
        )
        return {"questions": questions}
    except (ValueError, VectorStoreError, QuizServiceError) as exc:
        raise _handle_service_error(exc) from exc


@app.post("/api/summary")
def create_summary(payload: SummaryRequest) -> dict[str, Any]:
    """Summarize a selected PDF into 10 key-concept bullet points."""
    notes_store = _require_notes_store()
    try:
        bullets = summarize_pdf(
            vector_store=notes_store,
            selected_source=payload.selected_source,
        )
        return {"source": payload.selected_source, "bullets": bullets}
    except (ValueError, VectorStoreError, SummaryServiceError) as exc:
        raise _handle_service_error(exc) from exc


@app.get("/api/pyq")
def list_pyqs() -> dict[str, Any]:
    """List indexed PYQ papers and all extracted PYQ question records."""
    if not is_api_key_configured():
        return {"api_key_configured": False, "files": [], "questions": []}
    pyq_store = _require_pyq_store()
    try:
        return {
            "api_key_configured": True,
            "files": get_indexed_pyq_files(pyq_store),
            "questions": get_stored_pyq_questions(pyq_store),
        }
    except VectorStoreError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/pyq/upload")
async def upload_pyq(file: Annotated[UploadFile, File(...)]) -> dict[str, Any]:
    """Extract, tag, and store questions from an uploaded PYQ PDF."""
    pyq_store = _require_pyq_store()
    filename = file.filename or "pyq.pdf"
    try:
        file_bytes = await file.read()
        result = process_and_store_pyq(
            filename=filename,
            file_bytes=file_bytes,
            pyq_store=pyq_store,
        )
        files = get_indexed_pyq_files(pyq_store)
        questions = get_stored_pyq_questions(pyq_store)
    except (
        ValueError,
        PYQServiceError,
        EmbeddingServiceError,
        VectorStoreError,
    ) as exc:
        raise _handle_service_error(exc) from exc

    return {
        "result": {
            "status": result["status"],
            "filename": result["filename"],
            "year": result["year"],
            "page_count": result["page_count"],
            "question_count": result["question_count"],
        },
        "files": files,
        "questions": questions,
    }


@app.get("/api/pyq/topics")
def pyq_important_topics() -> dict[str, Any]:
    """Compute top 5 most frequent topics and all topic frequencies from PYQs."""
    pyq_store = _require_pyq_store()
    try:
        return analyze_important_topics(pyq_store)
    except (ValueError, VectorStoreError) as exc:
        raise _handle_service_error(exc) from exc


@app.post("/api/pyq/similar")
def pyq_similar_questions(payload: SimilarQuestionsRequest) -> dict[str, Any]:
    """Generate 3-5 grounded practice questions similar to a PYQ or manual topic."""
    notes_store = _require_notes_store()
    pyq_store = _require_pyq_store()
    try:
        questions = generate_similar_questions(
            notes_store=notes_store,
            pyq_store=pyq_store,
            selected_pyq=payload.selected_pyq,
            manual_topic=payload.manual_topic,
        )
        return {"questions": questions}
    except (
        ValueError,
        EmbeddingServiceError,
        VectorStoreError,
        PYQServiceError,
    ) as exc:
        raise _handle_service_error(exc) from exc


@app.post("/api/pyq/hint")
def pyq_question_hint(payload: HintRequest) -> dict[str, Any]:
    """Generate a short ~2-line hint grounded strictly in uploaded notes."""
    notes_store = _require_notes_store()
    try:
        hint = generate_question_hint(
            question_text=payload.question_text,
            topic=payload.topic,
            notes_store=notes_store,
        )
        return {"hint": hint}
    except (
        ValueError,
        EmbeddingServiceError,
        VectorStoreError,
        PYQServiceError,
    ) as exc:
        raise _handle_service_error(exc) from exc


@app.get("/api/pyq/chapters")
def pyq_chapters() -> dict[str, Any]:
    """Return sorted unique chapters found in stored PYQ questions."""
    if not is_api_key_configured():
        return {"api_key_configured": False, "chapters": []}
    pyq_store = _require_pyq_store()
    try:
        return {
            "api_key_configured": True,
            "chapters": get_available_chapters(pyq_store),
        }
    except VectorStoreError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/pyq/practice")
def pyq_chapter_practice(payload: ChapterPracticeRequest) -> dict[str, Any]:
    """Generate a 5-question chapter-wise practice set grounded in notes."""
    notes_store = _require_notes_store()
    pyq_store = _require_pyq_store()
    try:
        questions = generate_chapter_practice_set(
            notes_store=notes_store,
            pyq_store=pyq_store,
            selected_chapter=payload.selected_chapter,
        )
        return {"chapter": payload.selected_chapter, "questions": questions}
    except (
        ValueError,
        EmbeddingServiceError,
        VectorStoreError,
        PYQServiceError,
    ) as exc:
        raise _handle_service_error(exc) from exc
