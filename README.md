# Study Buddy

**Study Buddy** is a local-first RAG (Retrieval-Augmented Generation) study assistant built with Python, Streamlit, LangChain, ChromaDB, PyPDF, and the Google Gemini API. Students can upload up to 3 PDF notes, chat strictly from their uploaded notes with page-level citations, take 5-question multiple-choice quizzes, and generate 10-bullet summaries.

## Features

- **PDF Upload & Duplicate Protection:** Accepts up to 3 PDFs per upload and uses SHA-256 content hashing to prevent duplicate embeddings.
- **Page-Preserving Chunking:** Extracts text page by page with PyPDF, cleans whitespace, and splits into 800-character chunks (100-character overlap) while keeping 1-indexed page numbers and source filenames.
- **Local Persistence:** Stores vector embeddings locally in `./chroma_db` via ChromaDB so uploaded notes remain available after restarting Streamlit.
- **Grounded Q&A + Strict Not-Found Handling:** Uses MMR retrieval (`k=5`, `fetch_k=20`) with relevance threshold checks and answer validation. Unrelated questions return: `Not found in your notes. Please upload the correct notes.`
- **Quiz Mode:** Generates 5 MCQs with 4 options, 1-line explanations, source citations, and instant score calculation (`X / 5`).
- **PDF Summarization:** Retrieves all chunks of a selected PDF, processes long files in batches, and produces 10 simple bullet points.
- **PYQ Analyzer:** Upload Previous Year Question (PYQ) PDFs (with 4-digit year in filename, e.g., `ML_2023.pdf`), extract and tag individual questions into a separate `pyq_questions` ChromaDB collection, view top 5 most frequent topics, generate 3–5 similar questions grounded in notes with 2-line hints, and create 5-question chapter-wise practice sets.



## End-to-End Architecture

```mermaid
flowchart TD
    UI["Streamlit UI (app.py)"] --> Init["Startup & API Key Check<br/>(config/settings.py)"]
    Init --> Store["Persistent ChromaDB<br/>(./chroma_db · study_buddy_notes)"]

    subgraph Ingestion ["PDF Ingestion Pipeline"]
        Upload["Upload 1–3 PDFs (<= 25 MB each)"] --> Validate["validate_upload_batch & validate_pdf_file"]
        Validate --> Hash["SHA-256 Hash (compute_sha256)"]
        Hash --> DupCheck{"document_exists<br/>in ChromaDB?"}
        DupCheck -- "Yes" --> Reuse["Skip embedding & reuse existing chunks"]
        DupCheck -- "No" --> Extract["PyPDF page-by-page extraction + clean_text"]
        Extract --> Chunk["RecursiveCharacterTextSplitter<br/>(800 chars / 100 overlap)"]
        Chunk --> Embed["Gemini Embeddings (gemini-embedding-001)"]
        Embed --> Store
    end

    UI --> Ingestion

    subgraph Modes ["Study Workflows"]
        direction TB
        Chat["Chat with Notes<br/>(chat_service.py)"]
        Quiz["Quiz Mode<br/>(quiz_service.py)"]
        Summary["PDF Summary<br/>(summary_service.py)"]
    end

    Store --> Modes
    UI --> Modes
```

---

## 2. Startup & Session Lifecycle

1. **Configuration loading (`config/settings.py`):**
   - Loads `.env` from the repository root (`BASE_DIR / ".env"`).
   - Resolves `GOOGLE_API_KEY`, `GEMINI_LLM_MODEL` (default `gemini-3.6-flash`), and `GEMINI_EMBEDDING_MODEL` (default `gemini-embedding-001`).
2. **UI & Session State (`app.py`):**
   - `_init_session_state()` initializes `messages`, `quiz_questions`, `quiz_submitted`, `summary_bullets`, `summary_source`, and `upload_notices`.
   - If `is_api_key_configured()` is `True`, `_load_vector_store()` opens (or creates) the persistent ChromaDB collection (`study_buddy_notes` at `./chroma_db` with cosine space).
3. **Sidebar hydration (`_render_sidebar()`):**
   - Queries `get_indexed_documents(vector_store)` to display all previously persisted PDFs, their page counts, and chunk counts.
   - Populates the **Search & Quiz Scope** selector (`All uploaded PDFs` or a specific PDF filename).

---

## 3. PDF Upload, Extraction & Indexing Workflow

Triggered when the user selects PDFs in the sidebar and clicks **Process PDFs**:

1. **Batch & File Validation (`utils/file_utils.py`):**
   - `validate_upload_batch()` enforces `1` to `3` (`MAX_UPLOAD_FILES`) files per upload.
   - `validate_pdf_file()` checks `.pdf` extension, non-empty bytes, `<= 25 MB` (`MAX_PDF_SIZE_MB`), and `%PDF-` header magic bytes.
2. **Hashing & Duplicate Protection (`services/pdf_service.py`, `services/vector_store.py`):**
   - `process_pdf()` computes `compute_sha256(file_bytes)`.
   - `add_processed_pdf()` calls `document_exists(vector_store, document_hash)`.
   - If the hash already exists in ChromaDB, re-embedding is skipped (`status: "duplicate"`) and an info notice is shown.
3. **Page Extraction & Chunking (`services/pdf_service.py`):**
   - `extract_pages_from_pdf()` reads the PDF with `pypdf.PdfReader`, rejects corrupted, encrypted/password-protected, empty, or image-only PDFs, and runs `clean_text()` on each 1-indexed page.
   - `chunk_pdf_pages()` splits each page via `RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=100)` into LangChain `Document` objects carrying metadata:
     - `source`: filename
     - `page`: 1-indexed page number
     - `document_hash`: SHA-256 digest
     - `chunk_index`: sequential chunk index
4. **Vector Persistence (`services/vector_store.py`):**
   - `vector_store.add_documents()` embeds chunks with `gemini-embedding-001` and stores them using deterministic IDs (`{document_hash}:{chunk_index}`).

---

## 4. Grounded Q&A Workflow (`Chat with Notes`)

```mermaid
sequenceDiagram
    actor Student
    participant UI as app.py (_render_chat_tab)
    participant Chat as chat_service.py
    participant Ret as retrieval_service.py
    participant DB as ChromaDB
    participant LLM as Gemini LLM
    participant Val as validation.py

    Student->>UI: Submit question
    UI->>Chat: answer_question(question, vector_store, selected_source)
    Chat->>Ret: retrieve_relevant_chunks(...)
    Ret->>DB: similarity_search_with_relevance_scores(k=5, filter)
    DB-->>Ret: Top 5 chunks + relevance scores
    alt No results or max(scores) < 0.35
        Ret-->>Chat: is_relevant = False
        Chat-->>UI: "Not found in your notes. Please upload the correct notes."
    else Relevant context found
        Ret->>DB: MMR search (k=5, fetch_k=20, filter)
        DB-->>Ret: Diverse top-5 Documents
        Ret-->>Chat: is_relevant = True, documents
        Chat->>LLM: CHAT_SYSTEM_PROMPT + numbered context + question (temp=0.0)
        LLM-->>Chat: Answer + "USED_SOURCES: [...]"
        Chat->>Val: parse_and_validate_chat_response(raw_answer, docs)
        Val-->>Chat: Verified answer + deduplicated (source, page) list
        Chat-->>UI: Render answer & formatted Sources box
    end
```

Key safeguards:
- **Input sanitization:** `sanitize_question()` strips excessive whitespace and rejects blank inputs.
- **Strict relevance gate:** Queries whose top similarity score falls below `RELEVANCE_SCORE_THRESHOLD` (`0.35`) short-circuit without calling the LLM.
- **Citation verification:** `parse_and_validate_chat_response()` parses `USED_SOURCES: [...]`, maps indices back to retrieved chunks only, strips the raw tag, and returns `NOT_FOUND_MESSAGE` if the model indicates the answer is missing.
- **Rolling history:** `_append_message()` caps `st.session_state.messages` at `MAX_CHAT_HISTORY` (`10`).

---

## 5. Quiz Generation & Scoring Workflow (`Quiz Mode`)

Triggered when the user clicks **Generate Quiz**:

1. **Chunk Loading & Sufficiency Check (`services/quiz_service.py`):**
   - Fetches either `get_documents_for_pdf(vector_store, selected_source)` or `get_all_documents(vector_store)`.
   - Verifies total note text is at least `_MIN_QUIZ_CONTENT_CHARS` (`150` characters).
2. **Balanced Sampling:**
   - `_select_quiz_chunks()` picks up to `12` evenly spaced chunks across the selected notes for broad coverage.
3. **Structured JSON Generation:**
   - Invokes Gemini with `QUIZ_SYSTEM_PROMPT`, `temperature=0.2`, `response_mime_type="application/json"`, and up to `max_retries=1` retry if parsing or validation fails.
4. **Validation (`utils/validation.py`):**
   - `validate_quiz_payload()` enforces:
     - `insufficient_context` handling.
     - Exactly `5` questions, each with 4 non-empty options (`A`–`D`), valid `correct_answer`, non-empty `explanation`, and a verified `(source, page)` matching the sampled chunks.
5. **Interactive Scoring (`app.py`):**
   - Renders a Streamlit form (`study_buddy_quiz_form`). On **Submit Quiz**, computes `score / 5` and displays per-question explanations and page citations.

---

## 6. PDF Summarization Workflow (`PDF Summary`)

Triggered when the user selects a PDF and clicks **Summarize This PDF**:

1. **Load Ordered Chunks:** `get_documents_for_pdf(vector_store, selected_source)` retrieves all chunks sorted by `(source, page, chunk_index)`.
2. **Batching (`_batch_documents` in `services/summary_service.py`):**
   - Groups chunks into batches bounded by `max_chars_per_batch=12000`.
3. **Single-Pass vs. Map-Reduce Summarization:**
   - **1 batch (short PDF):** Sends formatted chunks directly with `FINAL_SUMMARY_SYSTEM_PROMPT`.
   - **Multiple batches (long PDF):**
     1. *Map step:* `_summarize_batch()` summarizes each batch via `BATCH_SUMMARY_SYSTEM_PROMPT` into JSON `{"key_points": [...]}`.
     2. *Reduce step:* Combines all intermediate key points and invokes Gemini with `FINAL_SUMMARY_SYSTEM_PROMPT` (`temperature=0.1`, `response_mime_type="application/json"`).
4. **Output Validation:** `validate_summary_bullets()` strips list prefixes and verifies that the final `"bullets"` array contains **exactly 10** non-empty bullet points.

---

## 7. Key Configuration & Module Reference

| Setting / Constant | Value | Location |
| --- | --- | --- |
| `GEMINI_LLM_MODEL` | `gemini-3.6-flash` (env-overridable) | `config/settings.py` |
| `GEMINI_EMBEDDING_MODEL` | `gemini-embedding-001` (env-overridable) | `config/settings.py` |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `800` / `100` chars | `config/settings.py` |
| `CHROMA_COLLECTION_NAME` | `study_buddy_notes` | `config/settings.py` |
| `PYQ_COLLECTION_NAME` | `pyq_questions` | `config/settings.py` |
| `CHROMA_PERSIST_DIR` | `./chroma_db` | `config/settings.py` |
| `RETRIEVAL_K` / `RETRIEVAL_FETCH_K` | `5` / `20` | `config/settings.py` |
| `RELEVANCE_SCORE_THRESHOLD` | `0.35` | `config/settings.py` |
| `MAX_UPLOAD_FILES` / `MAX_PDF_SIZE_MB` | `3` files / `25` MB | `config/settings.py` |
| `MAX_CHAT_HISTORY` | `10` messages | `config/settings.py` |
| Quiz chunk sample limit | `12` chunks (`>= 150` chars required) | `services/quiz_service.py` |
| Summary batch limit | `12000` chars per batch → `10` bullets | `services/summary_service.py` |

### Module Responsibilities

| Path | Responsibility |
| --- | --- |
| `app.py` | Streamlit layout, sidebar upload/scope controls, Chat / Quiz / Summary / PYQ Analyzer tabs |
| `config/settings.py` | Environment loading, model names, chunking/retrieval limits, API key checks |
| `prompts/` | System and user prompt builders for chat, 5-MCQ quiz, 10-bullet summary, and PYQ Analyzer |
| `services/pdf_service.py` | PDF validation, SHA-256 hashing, PyPDF extraction, metadata-preserving chunking |
| `services/pyq_service.py` | PYQ upload/year extraction, batched question extraction, `pyq_questions` storage, topic analysis, similar questions, hints, and chapter practice |
| `services/embedding_service.py` | Gemini embedding client wrapper and vector dimension/type validation |
| `services/vector_store.py` | Persistent ChromaDB collection management and duplicate hash checks |
| `services/retrieval_service.py` | Relevance threshold filtering, MMR retrieval, and prompt context formatting |
| `services/chat_service.py` | Grounded RAG Q&A orchestration and source citation verification |
| `services/quiz_service.py` | Chunk sampling, structured 5-MCQ generation, retry & validation |
| `services/summary_service.py` | Character-bounded batched PDF summarization into 10 bullets |
| `utils/file_utils.py` | Upload batch limits, PDF header/size validation, SHA-256 hashing |
| `utils/text_utils.py` | Extracted text normalization and user question sanitization |
| `utils/validation.py` | Chat citation, JSON extraction, quiz payload, and 10-bullet validators |
| `utils/verify_setup.py` | Environment and Gemini API connectivity verification script |


## Project Structure

```text
StudyBuddy/
├── app.py                     # Streamlit UI
├── requirements.txt           # Pinned dependencies
├── .env.example               # Environment variable template
├── .gitignore                 # Excludes .env, .venv, and chroma_db
├── .streamlit/config.toml     # Clean light-blue Streamlit theme
├── config/
│   └── settings.py            # Constants, model names, and API key loader
├── prompts/
│   ├── chat_prompt.py         # Strict RAG chat system prompt
│   ├── pyq_prompt.py          # PYQ extraction, similar questions, hints & practice prompts
│   ├── quiz_prompt.py         # Structured 5-MCQ JSON prompt
│   └── summary_prompt.py      # Batch & 10-bullet summary prompts
├── services/
│   ├── pdf_service.py         # PyPDF extraction and chunking
│   ├── pyq_service.py         # PYQ Analyzer service & pyq_questions storage
│   ├── embedding_service.py   # Google Gemini embedding wrapper
│   ├── vector_store.py        # Persistent ChromaDB + SHA-256 checks
│   ├── retrieval_service.py   # MMR search + relevance threshold
│   ├── chat_service.py        # Grounded Q&A service
│   ├── quiz_service.py        # 5-MCQ generation & validation
│   └── summary_service.py     # Batched 10-bullet PDF summarization
├── utils/
│   ├── file_utils.py          # PDF validation and SHA-256 hashing
│   ├── text_utils.py          # Whitespace cleanup and query sanitization
│   ├── validation.py          # Citation, quiz, and summary validators
│   └── verify_setup.py        # Environment and Gemini API checker
├── notes/
│   ├── ML_2023.pdf            # Sample 10-question Machine Learning PYQ PDF
│   └── sample_notes.pdf       # Sample 3-page Data Structures PDF
└── tests/
    ├── test_setup.py
    ├── test_pdf.py
    ├── test_chunking.py
    ├── test_retrieval.py
    ├── test_chat.py
    ├── test_quiz.py
    └── test_pyq.py
```

## Setup

1. Activate the virtual environment:
   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```
2. Add your Google Gemini API key to `.env` (never commit `.env`):
   ```env
   GOOGLE_API_KEY=your_actual_google_api_key
   ```
   *(Optional: if your API account uses a different active Flash model ID, set `GEMINI_LLM_MODEL=...` in `.env`.)*
3. Verify the environment and Gemini API connection:
   ```powershell
   python -m utils.verify_setup
   ```

## Running the App

```powershell
streamlit run app.py
```

## Running Tests & Linting

```powershell
pytest -q
ruff check .
```

## Manual Testing Walkthrough

1. Start the app with `streamlit run app.py`.
2. Upload `notes/sample_notes.pdf` in the sidebar and click **Process PDFs**.
3. Ask *"What principle does a stack follow?"* → Expected: LIFO, citing `sample_notes.pdf - Page 1`.
4. Ask *"What is machine learning?"* → Expected: `Not found in your notes. Please upload the correct notes.`
5. Re-upload `notes/sample_notes.pdf` → Expected: duplicate notice reusing existing vectors.
6. Open **Quiz Mode** and click **Generate Quiz** → Expected: 5 MCQs with scoring out of 5.
7. Open **PDF Summary**, select `sample_notes.pdf`, and click **Summarize This PDF** → Expected: 10 simple bullets.
8. Restart Streamlit → Expected: `sample_notes.pdf` remains listed under **Uploaded PDFs**.
9. Open **PYQ Analyzer**, upload `notes/ML_2023.pdf`, and click **Process PYQ PDF** → Expected: year `2023`, `10` extracted questions displayed in the table, **Show Important Topics** highlights top 5 topics, **Give Similar Questions** + **Show Hint** use supporting notes, and **Generate Practice Set** produces 5 chapter-locked questions.
