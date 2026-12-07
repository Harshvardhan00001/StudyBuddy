# StudyBuddy Workspace Rules

## Streamlit Performance & Caching
- Cache persistent clients (`get_vector_store()`, `get_pyq_vector_store()`) with `@st.cache_resource` so UI edits and navigation clicks do not re-initialize embedding models or reopen ChromaDB connections on every rerun.
- Cache read-only collection listings (`get_indexed_documents`, `get_indexed_pyq_files`, `get_stored_pyq_questions`) with `@st.cache_data` and explicitly call `.clear()` only after a successful PDF or PYQ upload.
- Lazy-load page-specific queries (such as `get_stored_pyq_questions`) only inside the pages that display them instead of fetching them unconditionally in `main()`.

## StudyBuddy UI Guardrails
- Never add mock data, synthetic metrics (e.g., computed progress percentages or fake trend indicators), or UI controls for features that do not exist in `services/`.
- Do not add charts or graphs to the UI unless explicitly requested.
- Keep brand assets (`assets/logo.jpg` and `assets/favicon.png`) wired cleanly in `app.py` with `.exists()` guards and `width="stretch"` (avoid deprecated `use_container_width`).
