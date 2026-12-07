"""MMR semantic retrieval and relevance threshold validation service."""

from dataclasses import dataclass
from typing import Any

from langchain_chroma import Chroma
from langchain_core.documents import Document

from config.settings import RELEVANCE_SCORE_THRESHOLD, RETRIEVAL_FETCH_K, RETRIEVAL_K
from services.vector_store import VectorStoreError
from utils.text_utils import sanitize_question


@dataclass(frozen=True)
class RetrievalResult:
    """Outcome of semantic retrieval including relevance validation."""

    is_relevant: bool
    documents: list[Document]
    scores: list[float]


def retrieve_relevant_chunks(
    vector_store: Chroma,
    query: str,
    k: int = RETRIEVAL_K,
    fetch_k: int = RETRIEVAL_FETCH_K,
    selected_source: str | None = None,
    relevance_threshold: float = RELEVANCE_SCORE_THRESHOLD,
) -> RetrievalResult:
    """Retrieve top-k MMR chunks and validate that relevance meets the threshold."""
    cleaned_query = sanitize_question(query)
    metadata_filter: dict[str, Any] | None = (
        {"source": selected_source} if selected_source else None
    )

    try:
        scored_results = vector_store.similarity_search_with_relevance_scores(
            cleaned_query,
            k=k,
            filter=metadata_filter,
        )
    except Exception as exc:
        raise VectorStoreError("Failed to search notes in ChromaDB.") from exc

    if not scored_results:
        return RetrievalResult(is_relevant=False, documents=[], scores=[])

    scores = [float(score) for _, score in scored_results]
    if max(scores) < relevance_threshold:
        return RetrievalResult(is_relevant=False, documents=[], scores=scores)

    search_kwargs: dict[str, Any] = {
        "k": k,
        "fetch_k": max(fetch_k, k),
    }
    if metadata_filter:
        search_kwargs["filter"] = metadata_filter

    try:
        retriever = vector_store.as_retriever(
            search_type="mmr",
            search_kwargs=search_kwargs,
        )
        mmr_docs = retriever.invoke(cleaned_query)
    except Exception as exc:
        raise VectorStoreError("MMR retrieval failed while querying ChromaDB.") from exc

    if not mmr_docs:
        return RetrievalResult(is_relevant=False, documents=[], scores=scores)

    return RetrievalResult(is_relevant=True, documents=mmr_docs, scores=scores)


def format_context_for_prompt(docs: list[Document]) -> str:
    """Format retrieved chunks with numbered source and page headers."""
    blocks: list[str] = []
    for index, doc in enumerate(docs, start=1):
        source = doc.metadata.get("source", "Unknown.pdf")
        page = doc.metadata.get("page", "?")
        blocks.append(f"[{index}] Source: {source} | Page: {page}\n{doc.page_content}")
    return "\n\n---\n\n".join(blocks)
