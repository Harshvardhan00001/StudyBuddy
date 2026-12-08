"""Unit tests for the FastAPI backend wrapper in api_server.py."""

from types import SimpleNamespace

from fastapi.testclient import TestClient

import api_server

client = TestClient(api_server.app)


def test_health_check(monkeypatch) -> None:
    """Health endpoint returns app limits and API key configuration flag."""
    monkeypatch.setattr(api_server, "is_api_key_configured", lambda: True)
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["api_key_configured"] is True
    assert data["max_upload_files"] >= 1


def test_dashboard_without_api_key(monkeypatch) -> None:
    """Dashboard gracefully returns empty collections when API key is missing."""
    monkeypatch.setattr(api_server, "is_api_key_configured", lambda: False)
    response = client.get("/api/dashboard")
    assert response.status_code == 200
    assert response.json() == {
        "api_key_configured": False,
        "documents": [],
        "pyq_files": [],
        "pyq_questions": [],
    }


def test_chat_endpoint_returns_answer_and_sources(monkeypatch) -> None:
    """POST /api/chat forwards request to answer_question and returns payload."""
    monkeypatch.setattr(api_server, "is_api_key_configured", lambda: True)
    monkeypatch.setattr(api_server, "_cached_notes_store", lambda: object())
    monkeypatch.setattr(
        api_server,
        "answer_question",
        lambda question, vector_store, selected_source=None: {
            "answer": f"Answer for {question}",
            "sources": [{"source": "notes.pdf", "page": 2}],
            "found": True,
        },
    )

    response = client.post(
        "/api/chat",
        json={"question": "What is backpropagation?", "selected_source": "notes.pdf"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["found"] is True
    assert payload["sources"] == [{"source": "notes.pdf", "page": 2}]


def test_upload_notes_and_delete(monkeypatch, tmp_path) -> None:
    """POST /api/notes/upload and DELETE /api/notes/{filename} handle files cleanly."""
    monkeypatch.setattr(api_server, "is_api_key_configured", lambda: True)
    monkeypatch.setattr(api_server, "_cached_notes_store", lambda: object())
    monkeypatch.setattr(api_server, "UPLOADS_DIR", str(tmp_path))

    processed = SimpleNamespace(filename="lecture1.pdf", page_count=4, document_hash="abc")
    monkeypatch.setattr(api_server, "process_pdf", lambda name, raw: processed)
    monkeypatch.setattr(
        api_server,
        "add_processed_pdf",
        lambda store, proc: {
            "status": "indexed",
            "filename": proc.filename,
            "document_hash": proc.document_hash,
            "page_count": proc.page_count,
            "chunk_count": 7,
        },
    )
    monkeypatch.setattr(
        api_server,
        "get_indexed_documents",
        lambda store: [
            {
                "source": "lecture1.pdf",
                "document_hash": "abc",
                "page_count": 4,
                "chunk_count": 7,
            }
        ],
    )

    upload_resp = client.post(
        "/api/notes/upload",
        files=[("files", ("lecture1.pdf", b"%PDF-1.4\n...", "application/pdf"))],
    )
    assert upload_resp.status_code == 200
    body = upload_resp.json()
    assert body["notices"][0]["level"] == "success"
    assert (tmp_path / "lecture1.pdf").exists()

    monkeypatch.setattr(api_server, "delete_pdf", lambda store, name, uploads_dir: None)
    monkeypatch.setattr(api_server, "get_indexed_documents", lambda store: [])
    del_resp = client.delete("/api/notes/lecture1.pdf")
    assert del_resp.status_code == 200
    assert del_resp.json()["documents"] == []


def test_quiz_summary_and_pyq_endpoints(monkeypatch) -> None:
    """Quiz, summary, and PYQ endpoints forward structured service payloads."""
    monkeypatch.setattr(api_server, "is_api_key_configured", lambda: True)
    monkeypatch.setattr(api_server, "_cached_notes_store", lambda: object())
    monkeypatch.setattr(api_server, "_cached_pyq_store", lambda: object())

    monkeypatch.setattr(
        api_server,
        "generate_quiz",
        lambda vector_store, selected_source=None: [
            {
                "question": "Q1",
                "options": {"A": "1", "B": "2", "C": "3", "D": "4"},
                "correct_answer": "A",
                "explanation": "Because",
                "source": "notes.pdf",
                "page": 1,
            }
        ],
    )
    quiz_resp = client.post("/api/quiz", json={"selected_source": None})
    assert quiz_resp.status_code == 200
    assert len(quiz_resp.json()["questions"]) == 1

    monkeypatch.setattr(
        api_server,
        "summarize_pdf",
        lambda vector_store, selected_source: ["Point 1"],
    )
    sum_resp = client.post("/api/summary", json={"selected_source": "notes.pdf"})
    assert sum_resp.status_code == 200
    assert sum_resp.json()["bullets"] == ["Point 1"]

    monkeypatch.setattr(
        api_server,
        "analyze_important_topics",
        lambda store: {
            "top_topics": [{"Topic": "SVM", "Frequency": 3, "Years": "2023"}],
            "all_topics": [{"Topic": "SVM", "Frequency": 3, "Years": "2023"}],
        },
    )
    topics_resp = client.get("/api/pyq/topics")
    assert topics_resp.status_code == 200
    assert topics_resp.json()["top_topics"][0]["Topic"] == "SVM"
