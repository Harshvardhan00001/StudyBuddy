# StudyBuddy Workspace Rules

## Backend Performance & Caching (FastAPI)
- Cache persistent clients (`get_vector_store()`, `get_pyq_vector_store()`) in `api_server.py` (e.g., via `@lru_cache(maxsize=1)`) so requests do not re-initialize embedding models or reopen ChromaDB connections on every HTTP call.
- Load heavy or page-specific queries only on the routes/views that need them rather than unconditionally fetching everything when not required.

## StudyBuddy UI Guardrails (Next.js)
- Never add mock data, synthetic metrics (e.g., computed progress percentages or fake trend indicators), or UI controls for features that do not exist in `services/`.
- Do not add charts or graphs to the UI unless explicitly requested.
- Keep brand assets (`frontend/public/logo.jpg` and `frontend/public/favicon.png`) wired cleanly in the Next.js frontend.

## Dead Code & Unused Asset Hygiene
- After any migration, refactor, or feature removal, identify and remove unused files, dead functions/imports, obsolete tests/configs, and unreferenced starter/template assets (only after verifying zero references and obtaining user approval for important files, dependencies, or persistent data).
