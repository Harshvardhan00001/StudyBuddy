"""Study Buddy — Streamlit UI for chatting with your own PDF notes."""

from typing import Any

import streamlit as st

from config.settings import (
    MAX_CHAT_HISTORY,
    MAX_UPLOAD_FILES,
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
    get_indexed_documents,
    get_vector_store,
)
from utils.file_utils import validate_upload_batch

st.set_page_config(
    page_title="Study Buddy",
    layout="wide",
)

_CUSTOM_CSS = """
<style>
    .stApp {
        background-color: #FFFFFF;
    }
    .study-header {
        padding: 1rem 1.25rem;
        border: 1px solid #DBEAFE;
        border-radius: 10px;
        background-color: #F8FBFF;
        margin-bottom: 1rem;
    }
    .study-header h1 {
        margin: 0 0 0.25rem 0;
        color: #1E3A8A;
        font-size: 1.85rem;
    }
    .study-header p {
        margin: 0;
        color: #475569;
        font-size: 0.95rem;
    }
    .source-box {
        background-color: #F4F8FF;
        border-left: 3px solid #2563EB;
        padding: 0.6rem 0.9rem;
        border-radius: 4px;
        margin-top: 0.5rem;
        font-size: 0.9rem;
    }
    .doc-card {
        background-color: #FFFFFF;
        border: 1px solid #DBEAFE;
        border-radius: 8px;
        padding: 0.55rem 0.75rem;
        margin-bottom: 0.45rem;
        font-size: 0.88rem;
    }
</style>
"""


def _init_session_state() -> None:
    """Initialize Streamlit session state keys safely."""
    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "quiz_questions" not in st.session_state:
        st.session_state.quiz_questions = []
    if "quiz_submitted" not in st.session_state:
        st.session_state.quiz_submitted = False
    if "summary_bullets" not in st.session_state:
        st.session_state.summary_bullets = []
    if "summary_source" not in st.session_state:
        st.session_state.summary_source = ""
    if "upload_notices" not in st.session_state:
        st.session_state.upload_notices = []
    if "pyq_upload_notice" not in st.session_state:
        st.session_state.pyq_upload_notice = None
    if "pyq_last_upload" not in st.session_state:
        st.session_state.pyq_last_upload = None
    if "pyq_topic_analysis" not in st.session_state:
        st.session_state.pyq_topic_analysis = None
    if "pyq_similar_questions" not in st.session_state:
        st.session_state.pyq_similar_questions = []
    if "pyq_hints" not in st.session_state:
        st.session_state.pyq_hints = {}
    if "pyq_practice_questions" not in st.session_state:
        st.session_state.pyq_practice_questions = []
    if "pyq_practice_chapter" not in st.session_state:
        st.session_state.pyq_practice_chapter = ""


def _append_message(
    role: str,
    content: str,
    sources: list[dict[str, Any]] | None = None,
) -> None:
    """Append a chat message and trim session history to MAX_CHAT_HISTORY."""
    st.session_state.messages.append(
        {
            "role": role,
            "content": content,
            "sources": sources or [],
        }
    )
    if len(st.session_state.messages) > MAX_CHAT_HISTORY:
        st.session_state.messages = st.session_state.messages[-MAX_CHAT_HISTORY:]


def _format_sources_html(sources: list[dict[str, Any]]) -> str:
    """Format validated citations into a clean numbered HTML block."""
    items = "".join(
        f"<div>{idx}. {src['source']} - Page {src['page']}</div>"
        for idx, src in enumerate(sources, start=1)
    )
    return f"<div class='source-box'><strong>Sources:</strong>{items}</div>"


def _load_vector_store() -> Any:
    """Load the persistent ChromaDB store when API credentials are configured."""
    if not is_api_key_configured():
        return None
    return get_vector_store()


def _load_pyq_store() -> Any:
    """Load the persistent ChromaDB collection for PYQ questions."""
    if not is_api_key_configured():
        return None
    return get_pyq_vector_store()


def _handle_pdf_upload(uploaded_files: list[Any], vector_store: Any) -> None:
    """Validate, extract, embed, and store up to 3 uploaded PDFs."""
    notices: list[tuple[str, str]] = []
    try:
        validate_upload_batch(uploaded_files, max_files=MAX_UPLOAD_FILES)
    except ValueError as exc:
        st.session_state.upload_notices = [("error", str(exc))]
        return

    if vector_store is None:
        st.session_state.upload_notices = [
            ("error", "Add your GOOGLE_API_KEY to .env before processing PDFs.")
        ]
        return

    with st.spinner("Reading, chunking, and indexing your PDF notes..."):
        for uploaded_file in uploaded_files:
            try:
                file_bytes = uploaded_file.getvalue()
                processed = process_pdf(uploaded_file.name, file_bytes)
                result = add_processed_pdf(vector_store, processed)
                if result["status"] == "duplicate":
                    msg = (
                        f"{processed.filename} ({processed.page_count} pages) "
                        "is already indexed — reused existing notes."
                    )
                    notices.append(("info", msg))
                else:
                    msg = (
                        f"Indexed {processed.filename} "
                        f"({processed.page_count} pages, {result['chunk_count']} chunks)."
                    )
                    notices.append(("success", msg))
            except (ValueError, EmbeddingServiceError, VectorStoreError) as exc:
                notices.append(("error", str(exc)))

    st.session_state.upload_notices = notices


def _render_sidebar(vector_store: Any) -> tuple[list[dict[str, Any]], str | None]:
    """Render the PDF uploader, indexed notes list, and chat controls."""
    indexed_docs: list[dict[str, Any]] = []
    if vector_store is not None:
        try:
            indexed_docs = get_indexed_documents(vector_store)
        except VectorStoreError as exc:
            st.sidebar.error(str(exc))

    with st.sidebar:
        st.subheader("Upload Notes")
        st.caption(f"PDF files only (up to {MAX_UPLOAD_FILES} files per upload).")

        uploaded_files = st.file_uploader(
            "Choose PDF notes",
            type=["pdf"],
            accept_multiple_files=True,
            label_visibility="collapsed",
        )

        if st.button("Process PDFs", type="primary", use_container_width=True):
            _handle_pdf_upload(uploaded_files or [], vector_store)
            if vector_store is not None:
                try:
                    indexed_docs = get_indexed_documents(vector_store)
                except VectorStoreError:
                    pass

        for level, text in st.session_state.upload_notices:
            getattr(st, level)(text)

        st.divider()
        st.subheader("Uploaded PDFs")
        if not indexed_docs:
            st.caption("No notes indexed yet.")
        else:
            for doc in indexed_docs:
                st.markdown(
                    f"<div class='doc-card'><strong>{doc['source']}</strong><br>"
                    f"{doc['page_count']} page(s) · {doc['chunk_count']} chunks</div>",
                    unsafe_allow_html=True,
                )

        selected_source: str | None = None
        if indexed_docs:
            scope_options = ["All uploaded PDFs"] + [d["source"] for d in indexed_docs]
            chosen = st.selectbox("Search & Quiz Scope", options=scope_options)
            if chosen != "All uploaded PDFs":
                selected_source = chosen

        st.divider()
        if st.button("Clear Chat", use_container_width=True):
            st.session_state.messages = []
            st.rerun()

    return indexed_docs, selected_source


def _render_chat_tab(
    vector_store: Any,
    indexed_docs: list[dict[str, Any]],
    selected_source: str | None,
) -> None:
    """Render the grounded Q&A chat interface."""
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg["role"] == "assistant" and msg.get("sources"):
                st.markdown(
                    _format_sources_html(msg["sources"]),
                    unsafe_allow_html=True,
                )

    prompt = st.chat_input("Ask a question from your notes...")
    if not prompt:
        return

    if not indexed_docs or vector_store is None:
        st.warning("Please upload and process at least one PDF note first.")
        return

    _append_message("user", prompt)
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Searching your notes..."):
            try:
                result = answer_question(
                    question=prompt,
                    vector_store=vector_store,
                    selected_source=selected_source,
                )
                answer_text = result["answer"]
                sources = result["sources"]
            except (
                ValueError,
                EmbeddingServiceError,
                VectorStoreError,
                ChatServiceError,
            ) as exc:
                answer_text = str(exc)
                sources = []

        st.markdown(answer_text)
        if sources:
            st.markdown(_format_sources_html(sources), unsafe_allow_html=True)

    _append_message("assistant", answer_text, sources)


def _render_quiz_tab(
    vector_store: Any,
    indexed_docs: list[dict[str, Any]],
    selected_source: str | None,
) -> None:
    """Render the 5-question MCQ quiz generator and scoring view."""
    st.caption(
        "Generates 5 multiple-choice questions strictly from your uploaded notes."
    )

    if st.button("Generate Quiz", type="primary"):
        if not indexed_docs or vector_store is None:
            st.warning("Please upload and process PDF notes before generating a quiz.")
        else:
            with st.spinner("Creating 5 quiz questions from your notes..."):
                try:
                    st.session_state.quiz_questions = generate_quiz(
                        vector_store=vector_store,
                        selected_source=selected_source,
                    )
                    st.session_state.quiz_submitted = False
                except (ValueError, VectorStoreError, QuizServiceError) as exc:
                    st.error(str(exc))

    questions = st.session_state.quiz_questions
    if not questions:
        return

    with st.form("study_buddy_quiz_form"):
        user_answers: dict[int, str] = {}
        for idx, item in enumerate(questions):
            st.markdown(f"**Q{idx + 1}. {item['question']}**")
            option_labels = [
                f"{key}. {item['options'][key]}" for key in ("A", "B", "C", "D")
            ]
            choice = st.radio(
                label=f"Select answer for Q{idx + 1}",
                options=option_labels,
                key=f"quiz_q_{idx}",
                label_visibility="collapsed",
            )
            user_answers[idx] = choice.split(".", 1)[0] if choice else ""
            st.write("")

        submitted = st.form_submit_button("Submit Quiz", type="primary")
        if submitted:
            st.session_state.quiz_submitted = True

    if st.session_state.quiz_submitted:
        score = sum(
            1
            for idx, item in enumerate(questions)
            if user_answers.get(idx) == item["correct_answer"]
        )
        st.success(f"Score: {score} / {len(questions)}")

        for idx, item in enumerate(questions):
            chosen = user_answers.get(idx, "")
            correct = item["correct_answer"]
            status = "Correct" if chosen == correct else "Incorrect"
            st.markdown(
                f"**Q{idx + 1} ({status})** — Correct Answer: **{correct}**  \n"
                f"Explanation: {item['explanation']}  \n"
                f"Source: {item['source']} (Page {item['page']})"
            )


def _render_summary_tab(
    vector_store: Any,
    indexed_docs: list[dict[str, Any]],
) -> None:
    """Render the 10-bullet PDF summarization view."""
    if not indexed_docs or vector_store is None:
        st.info("Upload and process a PDF first to generate a 10-point summary.")
        return

    pdf_names = [doc["source"] for doc in indexed_docs]
    chosen_pdf = st.selectbox("Select a PDF to summarize", options=pdf_names)

    if st.button("Summarize This PDF", type="primary"):
        with st.spinner(f"Summarizing {chosen_pdf}..."):
            try:
                bullets = summarize_pdf(
                    vector_store=vector_store,
                    selected_source=chosen_pdf,
                )
                st.session_state.summary_bullets = bullets
                st.session_state.summary_source = chosen_pdf
            except (ValueError, VectorStoreError, SummaryServiceError) as exc:
                st.error(str(exc))

    if st.session_state.summary_bullets:
        st.subheader(f"Summary: {st.session_state.summary_source}")
        for bullet in st.session_state.summary_bullets:
            st.markdown(f"- {bullet}")


def _render_pyq_tab(notes_store: Any, pyq_store: Any) -> None:
    """Render the PYQ Analyzer tab (Upload, Question Extraction, and Table)."""
    st.subheader("1. Upload PYQ PDF")
    st.caption(
        "Upload a Previous Year Question paper PDF with a 4-digit year in the "
        "filename (for example: ML_2023.pdf)."
    )

    pyq_file = st.file_uploader(
        "Choose a PYQ PDF",
        type=["pdf"],
        accept_multiple_files=False,
        key="pyq_pdf_uploader",
    )

    if st.button("Process PYQ PDF", type="primary", key="process_pyq_btn"):
        if pyq_file is None:
            st.session_state.pyq_upload_notice = (
                "warning",
                "Please upload a PYQ PDF file first.",
            )
            st.session_state.pyq_last_upload = None
        elif pyq_store is None:
            st.session_state.pyq_upload_notice = (
                "error",
                "Add your GOOGLE_API_KEY to .env before processing PYQ PDFs.",
            )
            st.session_state.pyq_last_upload = None
        else:
            with st.spinner("Extracting and indexing PYQ questions..."):
                try:
                    result = process_and_store_pyq(
                        filename=pyq_file.name,
                        file_bytes=pyq_file.getvalue(),
                        pyq_store=pyq_store,
                    )
                    st.session_state.pyq_last_upload = result
                    if result["status"] == "duplicate":
                        msg = (
                            f"{result['filename']} (Year {result['year']}) "
                            "is already stored in pyq_questions — reusing existing records."
                        )
                        st.session_state.pyq_upload_notice = ("info", msg)
                    else:
                        msg = (
                            f"Extracted and saved {result['question_count']} questions "
                            f"from {result['filename']} (Year {result['year']})."
                        )
                        st.session_state.pyq_upload_notice = ("success", msg)
                except (
                    ValueError,
                    PYQServiceError,
                    EmbeddingServiceError,
                    VectorStoreError,
                ) as exc:
                    st.session_state.pyq_upload_notice = ("error", str(exc))
                    st.session_state.pyq_last_upload = None

    if st.session_state.pyq_upload_notice:
        level, msg = st.session_state.pyq_upload_notice
        getattr(st, level)(msg)

    if st.session_state.pyq_last_upload:
        info = st.session_state.pyq_last_upload
        col1, col2, col3 = st.columns(3)
        col1.metric("Uploaded File", info["filename"])
        col2.metric("Examination Year", str(info["year"]))
        col3.metric("Questions Found", str(info["question_count"]))

    if pyq_store is not None:
        try:
            stored_pyqs = get_indexed_pyq_files(pyq_store)
            all_questions = get_stored_pyq_questions(pyq_store)
        except VectorStoreError as exc:
            st.error(str(exc))
            stored_pyqs = []
            all_questions = []

        if stored_pyqs:
            st.divider()
            st.subheader("Stored PYQ Papers")
            for item in stored_pyqs:
                st.markdown(
                    f"- **{item['source_file']}** (Year: {item['year']}, "
                    f"Questions: {item['question_count']})"
                )

        st.divider()
        st.subheader("2. Extracted Questions")
        if not all_questions:
            st.caption("No PYQ questions extracted yet.")
        else:
            table_rows = [
                {
                    "Question": q["question"],
                    "Year": q["year"],
                    "Chapter": q["chapter"],
                    "Topic": q["topic"],
                    "Marks": q["marks"],
                }
                for q in all_questions
            ]
            st.dataframe(table_rows, use_container_width=True, hide_index=True)

        st.divider()
        st.subheader("3. Important Topics")
        if st.button("Show Important Topics", key="show_important_topics_btn"):
            try:
                st.session_state.pyq_topic_analysis = analyze_important_topics(
                    pyq_store
                )
            except (ValueError, VectorStoreError) as exc:
                st.session_state.pyq_topic_analysis = None
                st.info(str(exc))

        analysis = st.session_state.pyq_topic_analysis
        if analysis:
            st.success("Focus on these 5 topics first.")
            for rank, topic_row in enumerate(analysis["top_topics"], start=1):
                st.markdown(
                    f"{rank}. **{topic_row['Topic']}** — "
                    f"Appeared {topic_row['Frequency']} time(s) "
                    f"(Years: {topic_row['Years']})"
                )

            st.caption(
                "Note: Topic frequency is a revision indicator from your uploaded "
                "PYQs, not a guarantee of future examination questions."
            )
            st.dataframe(
                analysis["all_topics"],
                use_container_width=True,
                hide_index=True,
            )

        st.divider()
        st.subheader("4. Similar Questions")
        pyq_options: dict[str, dict[str, Any] | None] = {
            "-- Enter topic manually --": None
        }
        for idx, q in enumerate(all_questions, start=1):
            label = f"{idx}. [{q['year']}] {q['question'][:80]}"
            pyq_options[label] = q

        chosen_pyq_label = st.selectbox(
            "Select an existing PYQ question (optional)",
            options=list(pyq_options.keys()),
            key="pyq_similar_select",
        )
        manual_topic = st.text_input(
            "Or enter a topic manually",
            placeholder="e.g., XGBoost",
            key="pyq_manual_topic_input",
        )

        if st.button("Give Similar Questions", key="give_similar_btn"):
            with st.spinner("Generating grounded similar questions..."):
                try:
                    generated = generate_similar_questions(
                        notes_store=notes_store,
                        pyq_store=pyq_store,
                        selected_pyq=pyq_options[chosen_pyq_label],
                        manual_topic=manual_topic,
                    )
                    st.session_state.pyq_similar_questions = generated
                    st.session_state.pyq_hints = {}
                except (
                    ValueError,
                    EmbeddingServiceError,
                    VectorStoreError,
                    PYQServiceError,
                ) as exc:
                    st.session_state.pyq_similar_questions = []
                    st.session_state.pyq_hints = {}
                    st.warning(str(exc))

        for idx, sim_q in enumerate(st.session_state.pyq_similar_questions):
            st.markdown(
                f"**Q{idx + 1}. {sim_q['question']}**  \n"
                f"Topic: {sim_q['topic']} · Marks: {sim_q['marks']}"
            )
            if st.button("Show Hint", key=f"show_hint_btn_{idx}"):
                with st.spinner("Finding hint from your notes..."):
                    try:
                        hint_text = generate_question_hint(
                            question_text=sim_q["question"],
                            topic=sim_q["topic"],
                            notes_store=notes_store,
                        )
                        st.session_state.pyq_hints[idx] = ("info", hint_text)
                    except (
                        ValueError,
                        EmbeddingServiceError,
                        VectorStoreError,
                        PYQServiceError,
                    ) as exc:
                        st.session_state.pyq_hints[idx] = ("warning", str(exc))

            if idx in st.session_state.pyq_hints:
                hint_level, hint_msg = st.session_state.pyq_hints[idx]
                getattr(st, hint_level)(f"Hint: {hint_msg}")

        st.divider()
        st.subheader("5. Chapter-wise Practice")
        try:
            chapters = get_available_chapters(pyq_store)
        except VectorStoreError as exc:
            st.error(str(exc))
            chapters = []
        if not chapters:
            st.caption(
                "No chapters identified yet. Upload PYQ papers with chapter tags first."
            )
        else:
            selected_chapter = st.selectbox(
                "Select a Chapter",
                options=chapters,
                key="pyq_chapter_select",
            )
            if st.button("Generate Practice Set", key="generate_practice_btn"):
                with st.spinner(
                    f"Generating 5 practice questions for Chapter {selected_chapter}..."
                ):
                    try:
                        practice_set = generate_chapter_practice_set(
                            notes_store=notes_store,
                            pyq_store=pyq_store,
                            selected_chapter=selected_chapter,
                        )
                        st.session_state.pyq_practice_questions = practice_set
                        st.session_state.pyq_practice_chapter = selected_chapter
                    except (
                        ValueError,
                        EmbeddingServiceError,
                        VectorStoreError,
                        PYQServiceError,
                    ) as exc:
                        st.session_state.pyq_practice_questions = []
                        st.session_state.pyq_practice_chapter = ""
                        st.warning(str(exc))

            if st.session_state.pyq_practice_questions:
                st.markdown(
                    f"#### Chapter {st.session_state.pyq_practice_chapter} – Practice Set"
                )
                for idx, pq in enumerate(
                    st.session_state.pyq_practice_questions, start=1
                ):
                    st.markdown(
                        f"**Question {idx}: {pq['question']}**  \n"
                        f"- Topic: {pq['topic']}  \n"
                        f"- Marks: {pq['marks']}  \n"
                        f"- Difficulty: {pq['difficulty']}"
                    )


def main() -> None:
    """Run the Study Buddy Streamlit application."""
    st.markdown(_CUSTOM_CSS, unsafe_allow_html=True)
    _init_session_state()

    st.markdown(
        "<div class='study-header'>"
        "<h1>Study Buddy</h1>"
        "<p>Chat with your own PDF notes. Every answer, quiz question, and summary "
        "is grounded strictly in your uploaded study materials.</p>"
        "</div>",
        unsafe_allow_html=True,
    )

    if not is_api_key_configured():
        st.info(
            "GOOGLE_API_KEY is not configured yet. Add your key to the .env file "
            "and refresh this page to process PDFs and ask questions."
        )

    vector_store: Any = None
    pyq_store: Any = None
    try:
        vector_store = _load_vector_store()
        pyq_store = _load_pyq_store()
    except VectorStoreError as exc:
        st.error(str(exc))

    indexed_docs, selected_source = _render_sidebar(vector_store)

    chat_tab, quiz_tab, summary_tab, pyq_tab = st.tabs(
        ["Chat with Notes", "Quiz Mode", "PDF Summary", "PYQ Analyzer"]
    )
    with chat_tab:
        _render_chat_tab(vector_store, indexed_docs, selected_source)
    with quiz_tab:
        _render_quiz_tab(vector_store, indexed_docs, selected_source)
    with summary_tab:
        _render_summary_tab(vector_store, indexed_docs)
    with pyq_tab:
        _render_pyq_tab(vector_store, pyq_store)


if __name__ == "__main__":
    main()
