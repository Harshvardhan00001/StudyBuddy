"""Study Buddy — Streamlit UI for chatting with your own PDF notes."""

import html
from pathlib import Path
from typing import Any

import streamlit as st

from config.settings import (
    MAX_CHAT_HISTORY,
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

_ASSETS_DIR = Path(__file__).parent / "assets"
_LOGO_PATH = _ASSETS_DIR / "logo.jpg"
_FAVICON_PATH = _ASSETS_DIR / "favicon.png"

st.set_page_config(
    page_title="Study Buddy",
    page_icon=str(_FAVICON_PATH) if _FAVICON_PATH.exists() else None,
    layout="wide",
    initial_sidebar_state="expanded",
)

_NAV_ITEMS: list[tuple[str, str]] = [
    ("Dashboard", ":material/dashboard:"),
    ("Notes", ":material/description:"),
    ("AI Chat", ":material/chat_bubble_outline:"),
    ("Quiz", ":material/quiz:"),
    ("Summarize", ":material/summarize:"),
    ("PYQ Analyzer", ":material/analytics:"),
    ("Similar Questions", ":material/find_in_page:"),
    ("Chapter-wise Practice", ":material/menu_book:"),
]

_HERO_BOOKS_SVG = """
<svg width="140" height="106" viewBox="0 0 180 130" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <ellipse cx="92" cy="108" rx="64" ry="14" fill="#DBEAFE" opacity="0.75"/>
  <path d="M26 86L92 108L152 84L86 64L26 86Z" fill="#93C5FD"/>
  <path d="M26 86V98L92 120V108L26 86Z" fill="#3B82F6"/>
  <path d="M92 108V120L152 96V84L92 108Z" fill="#E0F2FE"/>
  <path d="M36 65L94 84L146 63L88 45L36 65Z" fill="#818CF8"/>
  <path d="M36 65V76L94 95V84L36 65Z" fill="#4F46E5"/>
  <path d="M94 84V95L146 74V63L94 84Z" fill="#EEF2FF"/>
  <path d="M92 10L148 29L92 48L36 29L92 10Z" fill="#1E293B"/>
  <path d="M62 38V50C62 55 75.5 60 92 60C108.5 60 122 55 122 50V38L92 48L62 38Z" fill="#334155"/>
  <path d="M138 32V52" stroke="#6C47FF" stroke-width="3" stroke-linecap="round"/>
  <circle cx="138" cy="54" r="3.5" fill="#6C47FF"/>
</svg>
"""

_BADGE_STYLES: dict[str, tuple[str, str]] = {
    "violet": ("#EDE9FE", "#5B21B6"),
    "indigo": ("#EEF2FF", "#4F46E5"),
    "mint": ("#DCFCE7", "#047857"),
    "amber": ("#FEF3C7", "#B45309"),
    "rose": ("#FEE2E2", "#B91C1C"),
    "slate": ("#F1F5F9", "#475569"),
}

_STAT_THEMES: dict[str, tuple[str, str, str]] = {
    "blue": (
        "linear-gradient(145deg, #FFFFFF 0%, #F0F7FF 68%, #DBEAFE 100%)",
        "#DBEAFE",
        "#2563EB",
    ),
    "mint": (
        "linear-gradient(145deg, #FFFFFF 0%, #ECFDF5 68%, #D1FAE5 100%)",
        "#D1FAE5",
        "#059669",
    ),
    "peach": (
        "linear-gradient(145deg, #FFFFFF 0%, #FFF7ED 68%, #FFEDD5 100%)",
        "#FFEDD5",
        "#D97706",
    ),
    "lavender": (
        "linear-gradient(145deg, #FFFFFF 0%, #F5F3FF 68%, #EDE9FE 100%)",
        "#EDE9FE",
        "#6C47FF",
    ),
}

_STAT_ICONS: dict[str, str] = {
    "notes": (
        "<svg width='20' height='20' viewBox='0 0 24 24' fill='none' "
        "stroke='currentColor' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'>"
        "<path d='M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z'/>"
        "<polyline points='14 2 14 8 20 8'/>"
        "<line x1='16' y1='13' x2='8' y2='13'/><line x1='16' y1='17' x2='8' y2='17'/>"
        "</svg>"
    ),
    "chunks": (
        "<svg width='20' height='20' viewBox='0 0 24 24' fill='none' "
        "stroke='currentColor' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'>"
        "<polygon points='12 2 2 7 12 12 22 7 12 2'/>"
        "<polyline points='2 17 12 22 22 17'/>"
        "<polyline points='2 12 12 17 22 12'/>"
        "</svg>"
    ),
    "papers": (
        "<svg width='20' height='20' viewBox='0 0 24 24' fill='none' "
        "stroke='currentColor' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'>"
        "<path d='M4 19.5A2.5 2.5 0 0 1 6.5 17H20'/>"
        "<path d='M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z'/>"
        "</svg>"
    ),
    "questions": (
        "<svg width='20' height='20' viewBox='0 0 24 24' fill='none' "
        "stroke='currentColor' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'>"
        "<circle cx='12' cy='12' r='10'/>"
        "<path d='M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3'/>"
        "<line x1='12' y1='17' x2='12.01' y2='17'/>"
        "</svg>"
    ),
}

_CUSTOM_CSS = """
<style>
    /* Global pastel canvas & typography */
    .stApp {
        background: linear-gradient(135deg, #F6F7FF 0%, #EEF4FF 48%, #EFFCF8 100%);
        color: #0F172A;
    }
    header[data-testid="stHeader"] {
        background: transparent;
    }
    [data-testid="stAppDeployButton"],
    #MainMenu {
        display: none !important;
    }
    .block-container {
        padding-top: 1.2rem;
        padding-bottom: 2.5rem;
        max-width: 1240px;
    }

    /* Sidebar shell & navigation */
    section[data-testid="stSidebar"] {
        background-color: #FFFFFF;
        border-right: 1px solid #EAEFF8;
        box-shadow: 4px 0 24px rgba(99, 102, 241, 0.04);
    }
    [data-testid="stSidebarHeader"] {
        height: auto !important;
        min-height: 0 !important;
        padding: 0.35rem 0.6rem 0 0.6rem !important;
        margin-bottom: -0.65rem !important;
    }
    [data-testid="stSidebarUserContent"] {
        padding: 0 0.9rem 0.85rem 0.9rem !important;
    }
    section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"] {
        gap: 0.2rem !important;
    }
    section[data-testid="stSidebar"] [data-testid="stImage"] {
        margin-top: -0.35rem;
        padding-bottom: 0.45rem;
        margin-bottom: 0.2rem;
        border-bottom: 1px solid #F1F4FA;
    }
    section[data-testid="stSidebar"] hr {
        margin: 0.45rem 0 !important;
    }
    .sb-brand {
        display: flex;
        align-items: center;
        gap: 0.65rem;
        padding: 0.25rem 0.45rem 0.75rem 0.45rem;
        margin-bottom: 0.35rem;
        border-bottom: 1px solid #F1F4FA;
    }
    .sb-brand-text {
        font-size: 1.24rem;
        font-weight: 800;
        color: #0F172A;
        letter-spacing: -0.025em;
    }
    .sb-brand-accent {
        color: #6C47FF;
    }
    section[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-secondary"],
    section[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-tertiary"] {
        width: 100% !important;
        display: flex !important;
        justify-content: flex-start !important;
        align-items: center !important;
        text-align: left !important;
        border-radius: 12px !important;
        padding: 0.45rem 0.85rem !important;
        min-height: 0 !important;
        font-size: 0.92rem !important;
        transition: all 0.16s ease;
    }
    section[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-secondary"] > div,
    section[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-tertiary"] > div {
        width: 100% !important;
        display: flex !important;
        justify-content: flex-start !important;
        align-items: center !important;
        gap: 0.65rem !important;
    }
    section[data-testid="stSidebar"] .stButton button p {
        text-align: left !important;
        margin: 0 !important;
    }
    section[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-secondary"] {
        background: linear-gradient(135deg, #8B73FF 0%, #6347F5 100%) !important;
        color: #FFFFFF !important;
        border: none !important;
        font-weight: 600 !important;
        box-shadow: 0 6px 16px rgba(99, 71, 245, 0.28) !important;
    }
    section[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-secondary"] svg {
        color: #FFFFFF !important;
        fill: currentColor !important;
    }
    section[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-tertiary"] {
        background-color: transparent !important;
        color: #475569 !important;
        border: 1px solid transparent !important;
        font-weight: 500 !important;
    }
    section[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-tertiary"]:hover {
        background-color: #F4F3FF !important;
        color: #5B43F6 !important;
    }

    /* Main buttons */
    button[data-testid="stBaseButton-primary"] {
        background: linear-gradient(135deg, #7C5CFC 0%, #5B43F6 100%) !important;
        border: none !important;
        color: #FFFFFF !important;
        border-radius: 12px !important;
        font-weight: 600 !important;
        box-shadow: 0 6px 16px rgba(91, 67, 246, 0.28) !important;
    }
    button[data-testid="stBaseButton-primary"]:hover {
        background: linear-gradient(135deg, #6C47FF 0%, #4C35DE 100%) !important;
        box-shadow: 0 8px 20px rgba(91, 67, 246, 0.34) !important;
    }
    section.main button[data-testid="stBaseButton-secondary"] {
        background-color: #FFFFFF !important;
        border: 1px solid #E2E8F0 !important;
        color: #1E293B !important;
        border-radius: 12px !important;
        font-weight: 500 !important;
    }
    section.main button[data-testid="stBaseButton-secondary"]:hover {
        background-color: #F8FAFC !important;
        border-color: #CBD5E1 !important;
    }

    /* Quick Access pastel tiles */
    .st-key-dash_chat button,
    .st-key-dash_quiz button,
    .st-key-dash_sum button,
    .st-key-dash_pyq button,
    .st-key-dash_sim button,
    .st-key-dash_chap button {
        border-radius: 14px !important;
        padding: 0.72rem 0.85rem !important;
        font-weight: 600 !important;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.03) !important;
    }
    .st-key-dash_chat button {
        background: linear-gradient(135deg, #F5F3FF 0%, #EDE9FE 100%) !important;
        border: 1px solid #DDD6FE !important;
        color: #4C1D95 !important;
    }
    .st-key-dash_quiz button {
        background: linear-gradient(135deg, #ECFDF5 0%, #D1FAE5 100%) !important;
        border: 1px solid #A7F3D0 !important;
        color: #065F46 !important;
    }
    .st-key-dash_sum button {
        background: linear-gradient(135deg, #EFF6FF 0%, #DBEAFE 100%) !important;
        border: 1px solid #BFDBFE !important;
        color: #1E40AF !important;
    }
    .st-key-dash_pyq button {
        background: linear-gradient(135deg, #FFF7ED 0%, #FFEDD5 100%) !important;
        border: 1px solid #FED7AA !important;
        color: #9A3412 !important;
    }
    .st-key-dash_sim button {
        background: linear-gradient(135deg, #ECFEFF 0%, #CFFAFE 100%) !important;
        border: 1px solid #A5F3FC !important;
        color: #155E75 !important;
    }
    .st-key-dash_chap button {
        background: linear-gradient(135deg, #FDF2F8 0%, #FCE7F3 100%) !important;
        border: 1px solid #FBCFE8 !important;
        color: #9D174D !important;
    }

    /* Cards & containers */
    div[data-testid="stVerticalBlockBorderWrapper"] {
        background-color: rgba(255, 255, 255, 0.94);
        border: 1px solid #E8ECF6 !important;
        border-radius: 18px !important;
        box-shadow: 0 6px 24px rgba(15, 23, 42, 0.04);
    }
    div[data-testid="stVerticalBlockBorderWrapper"] h2,
    div[data-testid="stVerticalBlockBorderWrapper"] h3 {
        margin-top: 0 !important;
        padding-top: 0 !important;
    }

    /* Page header & Hero */
    .sb-page-header {
        margin-bottom: 0.75rem;
    }
    .sb-page-title {
        margin: 0 !important;
        padding: 0 !important;
        font-size: 1.8rem !important;
        font-weight: 800 !important;
        color: #0F172A;
        letter-spacing: -0.025em;
    }
    .sb-page-subtitle {
        margin: 0.2rem 0 0 0;
        font-size: 0.95rem;
        color: #475569;
    }
    .sb-hero-wrap {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 1rem;
        padding: 0.25rem 0 0.65rem 0;
    }
    .sb-hero-kicker {
        font-size: 1.25rem;
        font-weight: 600;
        color: #1E293B;
        line-height: 1.2;
    }
    .sb-hero-title {
        font-size: 2.35rem;
        font-weight: 800;
        color: #0F172A;
        letter-spacing: -0.03em;
        line-height: 1.1;
        margin: 0.1rem 0 0.35rem 0;
    }
    .sb-hero-accent {
        color: #6C47FF;
    }
    .sb-hero-sub {
        font-size: 0.98rem;
        color: #475569;
        margin: 0;
    }

    /* Dashboard stat cards */
    .sb-stat-card {
        border: 1px solid rgba(255, 255, 255, 0.95);
        border-radius: 18px;
        padding: 1.1rem 1.15rem;
        min-height: 124px;
        height: 100%;
        box-sizing: border-box;
        box-shadow: 0 6px 20px rgba(15, 23, 42, 0.045);
        display: flex;
        align-items: center;
        gap: 0.9rem;
        position: relative;
    }
    .sb-stat-icon {
        width: 46px;
        height: 46px;
        border-radius: 14px;
        display: flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }
    .sb-stat-body {
        flex: 1;
        min-width: 0;
    }
    .sb-stat-label {
        font-size: 0.84rem;
        font-weight: 600;
        color: #334155;
    }
    .sb-stat-value {
        font-size: 1.75rem;
        font-weight: 800;
        color: #0F172A;
        line-height: 1.15;
        margin-top: 0.2rem;
    }
    .sb-stat-sub {
        font-size: 0.76rem;
        color: #64748B;
        margin-top: 0.25rem;
    }

    /* Pill badges */
    .sb-badge {
        display: inline-flex;
        align-items: center;
        padding: 0.2rem 0.68rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        line-height: 1.4;
        margin-right: 0.4rem;
        margin-top: 0.2rem;
    }

    /* Document & list cards */
    .sb-doc-row {
        background-color: #FFFFFF;
        border: 1px solid #E8ECF6;
        border-radius: 14px;
        padding: 0.8rem 1rem;
        margin-bottom: 0.55rem;
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 0.75rem;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.025);
    }
    .sb-doc-left {
        display: flex;
        align-items: center;
        gap: 0.8rem;
        min-width: 0;
    }
    .sb-pdf-pill {
        width: 38px;
        height: 38px;
        border-radius: 10px;
        background: #FEE2E2;
        color: #DC2626;
        font-size: 0.72rem;
        font-weight: 800;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
        letter-spacing: 0.03em;
    }
    .sb-doc-title {
        font-weight: 600;
        color: #0F172A;
        font-size: 0.92rem;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .sb-doc-meta {
        font-size: 0.8rem;
        color: #64748B;
        margin-top: 0.12rem;
    }
    .sb-check-pill {
        width: 28px;
        height: 28px;
        border-radius: 999px;
        background: #DCFCE7;
        color: #059669;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        font-weight: 700;
        font-size: 0.88rem;
        flex-shrink: 0;
    }
    .sb-card-head {
        display: flex;
        align-items: center;
        gap: 0.6rem;
        margin-bottom: 0.35rem;
    }
    .sb-card-head-icon {
        width: 32px;
        height: 32px;
        border-radius: 10px;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }
    .sb-card-head-title {
        font-size: 1.15rem;
        font-weight: 700;
        color: #0F172A;
        margin: 0;
    }

    /* Chat styling */
    [data-testid="stChatMessage"] {
        background-color: #FFFFFF;
        border: 1px solid #E8ECF6;
        border-radius: 16px;
        padding: 0.95rem 1.1rem;
        margin-bottom: 0.75rem;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.025);
    }
    .source-box {
        background-color: #F5F3FF;
        border-left: 3px solid #6C47FF;
        padding: 0.65rem 0.9rem;
        border-radius: 8px;
        margin-top: 0.65rem;
        font-size: 0.88rem;
        color: #334155;
    }

    /* Sidebar status pill */
    .sb-sidebar-status {
        background: linear-gradient(145deg, #F7F6FF 0%, #FFFFFF 100%);
        border: 1px solid #E8E6FA;
        border-radius: 14px;
        padding: 0.75rem 0.85rem;
        font-size: 0.82rem;
        color: #475569;
    }

    /* Quiz 2x2 option result cards */
    .sb-quiz-opt {
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 0.68rem 0.88rem;
        background: #FFFFFF;
        font-size: 0.9rem;
        color: #1E293B;
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 0.5rem;
        margin-bottom: 0.4rem;
    }
    .sb-quiz-opt.correct {
        background: #ECFDF5;
        border-color: #10B981;
        color: #065F46;
        font-weight: 600;
    }
    .sb-quiz-opt.incorrect {
        background: #FEF2F2;
        border-color: #EF4444;
        color: #991B1B;
    }
</style>
"""


def _badge_html(text: str, variant: str = "violet") -> str:
    """Return an HTML pill badge using the Study Buddy color system."""
    bg, fg = _BADGE_STYLES.get(variant, _BADGE_STYLES["slate"])
    safe_text = html.escape(text)
    return (
        f"<span class='sb-badge' style='background:{bg};color:{fg};'>{safe_text}</span>"
    )


def _difficulty_variant(difficulty: str) -> str:
    """Map difficulty label to a pill badge color variant."""
    norm = difficulty.strip().lower()
    if norm == "hard":
        return "rose"
    if norm == "medium":
        return "amber"
    return "mint"


def _page_header(title: str, subtitle: str) -> None:
    """Render a consistent page title and subtitle header."""
    st.markdown(
        f"<div class='sb-page-header'>"
        f"<h1 class='sb-page-title'>{html.escape(title)}</h1>"
        f"<p class='sb-page-subtitle'>{html.escape(subtitle)}</p>"
        f"</div>",
        unsafe_allow_html=True,
    )


def _stat_card_html(
    label: str,
    value: int | str,
    subtitle: str,
    icon_key: str,
    theme: str = "blue",
) -> str:
    """Render a pastel-tinted KPI summary card backed by real ChromaDB counts."""
    card_bg, icon_bg, fg = _STAT_THEMES.get(theme, _STAT_THEMES["blue"])
    icon_svg = _STAT_ICONS.get(icon_key, "")
    return (
        f"<div class='sb-stat-card' style='background:{card_bg};'>"
        f"<div class='sb-stat-icon' style='background:{icon_bg};color:{fg};'>"
        f"{icon_svg}"
        "</div>"
        "<div class='sb-stat-body'>"
        f"<div class='sb-stat-label'>{html.escape(label)}</div>"
        f"<div class='sb-stat-value'>{html.escape(str(value))}</div>"
        f"<div class='sb-stat-sub'>{html.escape(subtitle)}</div>"
        "</div>"
        "</div>"
    )


def _doc_row_html(title: str, meta: str) -> str:
    """Render a file card with a red PDF badge and mint verification checkmark."""
    return (
        "<div class='sb-doc-row'>"
        "<div class='sb-doc-left'>"
        "<div class='sb-pdf-pill'>PDF</div>"
        "<div>"
        f"<div class='sb-doc-title'>{html.escape(title)}</div>"
        f"<div class='sb-doc-meta'>{html.escape(meta)}</div>"
        "</div>"
        "</div>"
        "<div class='sb-check-pill'>&#10003;</div>"
        "</div>"
    )


def _init_session_state() -> None:
    """Initialize Streamlit session state keys safely."""
    defaults: dict[str, Any] = {
        "active_page": "Dashboard",
        "selected_scope": "All uploaded PDFs",
        "messages": [],
        "quiz_questions": [],
        "quiz_answers": {},
        "quiz_submitted": False,
        "summary_bullets": [],
        "summary_source": "",
        "upload_notices": [],
        "notes_uploader_key": 0,
        "deleting_pdf": None,
        "delete_notice": None,
        "pyq_upload_notice": None,
        "pyq_last_upload": None,
        "pyq_topic_analysis": None,
        "pyq_similar_questions": [],
        "pyq_hints": {},
        "pyq_practice_questions": [],
        "pyq_practice_chapter": "",
    }
    for key, default in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = default


def _nav_to(page: str) -> None:
    """Switch the active sidebar page."""
    st.session_state.active_page = page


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
        f"<div>{idx}. {html.escape(str(src['source']))} · Page {html.escape(str(src['page']))}</div>"
        for idx, src in enumerate(sources, start=1)
    )
    return f"<div class='source-box'><strong>Sources</strong>{items}</div>"


@st.cache_resource(show_spinner=False)
def _get_cached_vector_store() -> Any:
    """Open and cache the persistent notes ChromaDB store across reruns."""
    return get_vector_store()


@st.cache_resource(show_spinner=False)
def _get_cached_pyq_store() -> Any:
    """Open and cache the persistent PYQ ChromaDB collection across reruns."""
    return get_pyq_vector_store()


@st.cache_data(ttl=300, show_spinner=False)
def _cached_indexed_documents(_vector_store: Any) -> list[dict[str, Any]]:
    """Cache indexed PDF metadata until a new PDF is uploaded."""
    return get_indexed_documents(_vector_store)


@st.cache_data(ttl=300, show_spinner=False)
def _cached_indexed_pyq_files(_pyq_store: Any) -> list[dict[str, Any]]:
    """Cache stored PYQ paper metadata until a new PYQ PDF is uploaded."""
    return get_indexed_pyq_files(_pyq_store)


@st.cache_data(ttl=300, show_spinner=False)
def _cached_stored_pyq_questions(_pyq_store: Any) -> list[dict[str, Any]]:
    """Cache stored PYQ question rows until a new PYQ PDF is uploaded."""
    return get_stored_pyq_questions(_pyq_store)


def _load_vector_store() -> Any:
    """Load the persistent ChromaDB store when API credentials are configured."""
    if not is_api_key_configured():
        return None
    return _get_cached_vector_store()


def _load_pyq_store() -> Any:
    """Load the persistent ChromaDB collection for PYQ questions."""
    if not is_api_key_configured():
        return None
    return _get_cached_pyq_store()


def _handle_pdf_upload(uploaded_files: list[Any], vector_store: Any) -> None:
    """Validate, extract, embed, and store up to 3 uploaded PDFs."""
    notices: list[tuple[str, str]] = []
    indexed_any = False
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
                    upload_path = resolve_upload_path(
                        processed.filename, uploads_dir=UPLOADS_DIR
                    )
                    if not upload_path.exists():
                        save_uploaded_pdf(
                            processed.filename, file_bytes, uploads_dir=UPLOADS_DIR
                        )
                    msg = (
                        f"{processed.filename} ({processed.page_count} pages) "
                        "is already indexed — reused existing notes."
                    )
                    notices.append(("info", msg))
                else:
                    try:
                        save_uploaded_pdf(
                            processed.filename, file_bytes, uploads_dir=UPLOADS_DIR
                        )
                    except OSError:
                        try:
                            delete_pdf(
                                vector_store,
                                processed.filename,
                                uploads_dir=UPLOADS_DIR,
                            )
                        except (ValueError, VectorStoreError):
                            pass
                        notices.append(
                            (
                                "error",
                                f"Could not save '{processed.filename}' to disk.",
                            )
                        )
                        continue
                    indexed_any = True
                    msg = (
                        f"Indexed {processed.filename} "
                        f"({processed.page_count} pages, {result['chunk_count']} chunks)."
                    )
                    notices.append(("success", msg))
            except (ValueError, EmbeddingServiceError, VectorStoreError) as exc:
                notices.append(("error", str(exc)))

    if indexed_any:
        _cached_indexed_documents.clear()
        st.session_state.notes_uploader_key += 1

    st.session_state.upload_notices = notices


def _render_sidebar(
    indexed_docs: list[dict[str, Any]],
) -> str | None:
    """Render the brand logo, primary navigation, and active study scope."""
    selected_source: str | None = None

    with st.sidebar:
        if _LOGO_PATH.exists():
            st.image(str(_LOGO_PATH), width="stretch")
        else:
            st.markdown(
                "<div class='sb-brand'>"
                "<span class='sb-brand-text'>Study <span class='sb-brand-accent'>Buddy</span></span>"
                "</div>",
                unsafe_allow_html=True,
            )

        for label, icon in _NAV_ITEMS:
            is_active = st.session_state.active_page == label
            if st.button(
                label,
                key=f"nav_btn_{label}",
                icon=icon,
                type="secondary" if is_active else "tertiary",
                use_container_width=True,
            ):
                _nav_to(label)
                st.rerun()

        st.divider()

        if indexed_docs:
            scope_options = ["All uploaded PDFs"] + [d["source"] for d in indexed_docs]
            if st.session_state.selected_scope not in scope_options:
                st.session_state.selected_scope = "All uploaded PDFs"
            chosen = st.selectbox(
                "Search & Quiz Scope",
                options=scope_options,
                key="selected_scope",
            )
            if chosen != "All uploaded PDFs":
                selected_source = chosen

        status_badge = (
            _badge_html("API Connected", "mint")
            if is_api_key_configured()
            else _badge_html("API Key Missing", "amber")
        )
        st.markdown(
            "<div class='sb-sidebar-status'>"
            f"<div style='margin-bottom:0.35rem;'>{status_badge}</div>"
            f"<div>{len(indexed_docs)} PDF note(s) indexed</div>"
            "</div>",
            unsafe_allow_html=True,
        )

    return selected_source


def _render_dashboard_page(
    indexed_docs: list[dict[str, Any]],
    stored_pyqs: list[dict[str, Any]],
    all_pyq_questions: list[dict[str, Any]],
) -> None:
    """Render the Study Buddy Dashboard matching the uploaded pastel design."""
    hero_col, art_col, cta_col = st.columns(
        [2.9, 1.15, 1.15], vertical_alignment="center"
    )
    with hero_col:
        st.markdown(
            "<div class='sb-hero-wrap'><div>"
            "<div class='sb-hero-kicker'>Welcome to</div>"
            "<div class='sb-hero-title'>Study <span class='sb-hero-accent'>Buddy</span></div>"
            "<p class='sb-hero-sub'>Your Notes. Your Questions. Your AI Study Partner.</p>"
            "</div></div>",
            unsafe_allow_html=True,
        )
    with art_col:
        st.markdown(_HERO_BOOKS_SVG, unsafe_allow_html=True)
    with cta_col:
        if st.button("+ Add Note \u2192", type="primary", use_container_width=True):
            _nav_to("Notes")
            st.rerun()

    total_pages = sum(int(d.get("page_count", 0)) for d in indexed_docs)
    total_chunks = sum(int(d.get("chunk_count", 0)) for d in indexed_docs)

    c1, c2, c3, c4 = st.columns(4)
    c1.markdown(
        _stat_card_html(
            "Notes Uploaded",
            len(indexed_docs),
            f"{total_pages} indexed page(s)",
            "notes",
            "blue",
        ),
        unsafe_allow_html=True,
    )
    c2.markdown(
        _stat_card_html(
            "Indexed Chunks",
            total_chunks,
            "Searchable note chunks",
            "chunks",
            "mint",
        ),
        unsafe_allow_html=True,
    )
    c3.markdown(
        _stat_card_html(
            "PYQ Papers",
            len(stored_pyqs),
            "Stored exam papers",
            "papers",
            "peach",
        ),
        unsafe_allow_html=True,
    )
    c4.markdown(
        _stat_card_html(
            "Extracted PYQs",
            len(all_pyq_questions),
            "Indexed exam questions",
            "questions",
            "lavender",
        ),
        unsafe_allow_html=True,
    )

    st.write("")
    left_col, right_col = st.columns([1.05, 1.25], gap="medium")

    with left_col, st.container(border=True):
        lh_col, view_col = st.columns([3, 1.2], vertical_alignment="center")
        with lh_col:
            st.markdown(
                "<div class='sb-card-head'>"
                "<div class='sb-card-head-icon' style='background:#EDE9FE;color:#6C47FF;'>"
                f"{_STAT_ICONS['notes']}"
                "</div>"
                "<h3 class='sb-card-head-title'>Indexed Notes</h3>"
                "</div>",
                unsafe_allow_html=True,
            )
        with view_col:
            if st.button(
                "View All \u2192", key="dash_view_all", use_container_width=True
            ):
                _nav_to("Notes")
                st.rerun()

        if not indexed_docs:
            st.caption("No study PDFs indexed yet.")
            if st.button("Upload First Note", key="dash_to_notes"):
                _nav_to("Notes")
                st.rerun()
        else:
            for doc in indexed_docs:
                st.markdown(
                    _doc_row_html(
                        doc["source"],
                        f"{doc['page_count']} page(s) · {doc['chunk_count']} chunks",
                    ),
                    unsafe_allow_html=True,
                )

    with right_col, st.container(border=True):
        bolt_svg = (
            "<svg width='18' height='18' viewBox='0 0 24 24' fill='currentColor'>"
            "<polygon points='13 2 3 14 12 14 11 22 21 10 12 10 13 2'/>"
            "</svg>"
        )
        st.markdown(
            "<div class='sb-card-head'>"
            "<div class='sb-card-head-icon' style='background:#FEF3C7;color:#F59E0B;'>"
            f"{bolt_svg}"
            "</div>"
            "<h3 class='sb-card-head-title'>Quick Access</h3>"
            "</div>",
            unsafe_allow_html=True,
        )
        st.caption(
            f"Open any study tool · {len(all_pyq_questions)} PYQ(s) across {len(stored_pyqs)} paper(s)"
        )
        r1c1, r1c2, r1c3 = st.columns(3)
        with r1c1:
            if st.button("AI Chat  \u203a", use_container_width=True, key="dash_chat"):
                _nav_to("AI Chat")
                st.rerun()
        with r1c2:
            if st.button("Quiz  \u203a", use_container_width=True, key="dash_quiz"):
                _nav_to("Quiz")
                st.rerun()
        with r1c3:
            if st.button("Summarize  \u203a", use_container_width=True, key="dash_sum"):
                _nav_to("Summarize")
                st.rerun()

        r2c1, r2c2, r2c3 = st.columns(3)
        with r2c1:
            if st.button(
                "PYQ Analyzer  \u203a", use_container_width=True, key="dash_pyq"
            ):
                _nav_to("PYQ Analyzer")
                st.rerun()
        with r2c2:
            if st.button(
                "Similar Qs  \u203a", use_container_width=True, key="dash_sim"
            ):
                _nav_to("Similar Questions")
                st.rerun()
        with r2c3:
            if st.button("Practice  \u203a", use_container_width=True, key="dash_chap"):
                _nav_to("Chapter-wise Practice")
                st.rerun()


def _render_chat_panel(
    vector_store: Any,
    indexed_docs: list[dict[str, Any]],
    selected_source: str | None,
    input_key: str,
    compact: bool = False,
) -> None:
    """Render grounded AI Chat messages and input (shared by Notes split & AI Chat)."""
    head_left, head_right = st.columns([3, 1.2], vertical_alignment="center")
    with head_left:
        if compact:
            st.subheader("AI Chat")
        else:
            _page_header(
                "AI Chat",
                "Ask questions grounded strictly in your uploaded PDF notes.",
            )
    with head_right:
        if st.button("Clear Chat", use_container_width=True, key=f"clear_{input_key}"):
            st.session_state.messages = []
            st.rerun()

    scope_label = selected_source or "All uploaded PDFs"
    st.markdown(
        _badge_html(f"Scope: {scope_label}", "indigo")
        + _badge_html(
            f"{len(indexed_docs)} PDF(s) ready",
            "mint" if indexed_docs else "amber",
        ),
        unsafe_allow_html=True,
    )
    st.write("")

    if not st.session_state.messages:
        if not indexed_docs:
            st.info("Upload and process at least one PDF in Notes before chatting.")
        elif compact:
            st.caption(
                "Ask any question below — answers include exact PDF and page citations."
            )
        else:
            with st.container(border=True):
                st.caption(
                    "Ask any question below — answers include exact PDF and page citations."
                )
    else:
        container_ctx = (
            st.container(height=360, border=False) if compact else st.container()
        )
        with container_ctx:
            for msg in st.session_state.messages:
                with st.chat_message(msg["role"]):
                    st.markdown(msg["content"])
                    if msg["role"] == "assistant" and msg.get("sources"):
                        st.markdown(
                            _format_sources_html(msg["sources"]),
                            unsafe_allow_html=True,
                        )

    prompt = st.chat_input("Ask a question from your notes...", key=input_key)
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


def _execute_single_delete(vector_store: Any, filename: str) -> None:
    """Delete one PDF from uploads and ChromaDB while keeping chat history intact."""
    if st.session_state.deleting_pdf is not None:
        return

    st.session_state.deleting_pdf = filename
    try:
        delete_pdf(vector_store, filename, uploads_dir=UPLOADS_DIR)
        _cached_indexed_documents.clear()
        st.session_state.upload_notices = []
        st.session_state.notes_uploader_key += 1
        if st.session_state.selected_scope == filename:
            st.session_state.selected_scope = "All uploaded PDFs"
        if st.session_state.summary_source == filename:
            st.session_state.summary_bullets = []
            st.session_state.summary_source = ""
        st.session_state.delete_notice = (
            "success",
            f"{filename} deleted successfully.",
        )
    except (ValueError, VectorStoreError):
        st.session_state.delete_notice = (
            "error",
            "Could not delete the PDF. Please try again.",
        )
    finally:
        st.session_state.deleting_pdf = None


def _execute_delete_all(vector_store: Any) -> None:
    """Delete all uploaded PDFs from uploads and ChromaDB, preserving chat history."""
    if st.session_state.deleting_pdf is not None:
        return

    st.session_state.deleting_pdf = "__ALL__"
    try:
        delete_all_pdfs(vector_store, uploads_dir=UPLOADS_DIR)
        _cached_indexed_documents.clear()
        st.session_state.upload_notices = []
        st.session_state.notes_uploader_key += 1
        st.session_state.selected_scope = "All uploaded PDFs"
        st.session_state.summary_bullets = []
        st.session_state.summary_source = ""
        st.session_state.delete_notice = (
            "success",
            "All PDFs deleted successfully.",
        )
    except (ValueError, VectorStoreError):
        st.session_state.delete_notice = (
            "error",
            "Could not delete all PDFs. Please try again.",
        )
    finally:
        st.session_state.deleting_pdf = None


@st.dialog("Delete PDF?")
def _confirm_delete_pdf_dialog(vector_store: Any, filename: str) -> None:
    """Ask confirmation before deleting an individual PDF."""
    st.write(f"Are you sure you want to delete {filename}?")
    is_busy = st.session_state.deleting_pdf is not None
    cancel_col, confirm_col = st.columns(2)
    with cancel_col:
        if st.button(
            "Cancel",
            key="cancel_delete_pdf_btn",
            disabled=is_busy,
            use_container_width=True,
        ):
            st.rerun()
    with confirm_col:
        btn_label = (
            "Deleting..."
            if st.session_state.deleting_pdf == filename
            else "Yes, Delete"
        )
        if st.button(
            btn_label,
            key="confirm_delete_pdf_btn",
            type="primary",
            disabled=is_busy,
            use_container_width=True,
        ):
            with st.spinner("Deleting..."):
                _execute_single_delete(vector_store, filename)
            st.rerun()


@st.dialog("Delete All PDFs?")
def _confirm_delete_all_dialog(vector_store: Any) -> None:
    """Ask confirmation before deleting all uploaded PDFs."""
    st.write(
        "Are you sure you want to delete all uploaded PDFs? This action cannot be undone."
    )
    is_busy = st.session_state.deleting_pdf is not None
    cancel_col, confirm_col = st.columns(2)
    with cancel_col:
        if st.button(
            "Cancel",
            key="cancel_delete_all_btn",
            disabled=is_busy,
            use_container_width=True,
        ):
            st.rerun()
    with confirm_col:
        btn_label = (
            "Deleting..."
            if st.session_state.deleting_pdf == "__ALL__"
            else "Yes, Delete All"
        )
        if st.button(
            btn_label,
            key="confirm_delete_all_btn",
            type="primary",
            disabled=is_busy,
            use_container_width=True,
        ):
            with st.spinner("Deleting..."):
                _execute_delete_all(vector_store)
            st.rerun()


def _render_notes_page(
    vector_store: Any,
    indexed_docs: list[dict[str, Any]],
    selected_source: str | None,
) -> list[dict[str, Any]]:
    """Render the split Notes + AI Chat screen shown in the video."""
    notes_col, chat_col = st.columns([1, 1.3], gap="medium")

    with notes_col, st.container(border=True):
        st.subheader("Notes")
        st.caption(
            f"Upload PDF files (up to {MAX_UPLOAD_FILES} files per upload batch)."
        )
        uploaded_files = st.file_uploader(
            "Choose PDF notes",
            type=["pdf"],
            accept_multiple_files=True,
            key=f"notes_pdf_uploader_{st.session_state.notes_uploader_key}",
            label_visibility="collapsed",
        )
        if st.button("Upload & Process", type="primary", use_container_width=True):
            _handle_pdf_upload(uploaded_files or [], vector_store)
            if vector_store is not None:
                try:
                    indexed_docs = _cached_indexed_documents(vector_store)
                except VectorStoreError:
                    pass

        for level, text in st.session_state.upload_notices:
            getattr(st, level)(text)

        if st.session_state.delete_notice:
            del_level, del_text = st.session_state.delete_notice
            getattr(st, del_level)(del_text)
            st.session_state.delete_notice = None

        st.divider()
        list_head_col, delete_all_col = st.columns(
            [1.4, 1.1], vertical_alignment="center"
        )
        with list_head_col:
            st.markdown("**Uploaded PDFs**")
        is_deleting = st.session_state.deleting_pdf is not None
        with delete_all_col:
            delete_all_label = (
                "Deleting..."
                if st.session_state.deleting_pdf == "__ALL__"
                else "Delete All PDFs"
            )
            if st.button(
                delete_all_label,
                key="delete_all_pdfs_btn",
                disabled=(not indexed_docs) or is_deleting or vector_store is None,
                use_container_width=True,
            ):
                _confirm_delete_all_dialog(vector_store)

        if not indexed_docs:
            st.caption("No PDFs uploaded yet.")
        else:
            for doc in indexed_docs:
                doc_name = doc["source"]
                row_col, del_btn_col = st.columns(
                    [3.3, 1.1], vertical_alignment="center"
                )
                with row_col:
                    st.markdown(
                        _doc_row_html(
                            doc_name,
                            f"{doc['page_count']} page(s) · {doc['chunk_count']} chunks",
                        ),
                        unsafe_allow_html=True,
                    )
                with del_btn_col:
                    btn_label = (
                        "Deleting..."
                        if st.session_state.deleting_pdf == doc_name
                        else "Delete"
                    )
                    if st.button(
                        btn_label,
                        key=f"delete_pdf_btn_{doc_name}",
                        disabled=is_deleting or vector_store is None,
                        use_container_width=True,
                    ):
                        _confirm_delete_pdf_dialog(vector_store, doc_name)

    with chat_col, st.container(border=True):
        _render_chat_panel(
            vector_store=vector_store,
            indexed_docs=indexed_docs,
            selected_source=selected_source,
            input_key="notes_split_chat_input",
            compact=True,
        )

    return indexed_docs


def _render_chat_page(
    vector_store: Any,
    indexed_docs: list[dict[str, Any]],
    selected_source: str | None,
) -> None:
    """Render the dedicated full-width AI Chat page."""
    _render_chat_panel(
        vector_store=vector_store,
        indexed_docs=indexed_docs,
        selected_source=selected_source,
        input_key="main_chat_input",
        compact=False,
    )


def _render_summary_card(
    vector_store: Any,
    indexed_docs: list[dict[str, Any]],
    compact: bool = False,
) -> None:
    """Render the Summarize card (shared by Quiz split panel and Summarize page)."""
    if compact:
        st.subheader("Summarize")
    else:
        _page_header(
            "Summarize",
            "Your Notes — Quick Summary of key concepts from any indexed PDF.",
        )

    if not indexed_docs or vector_store is None:
        st.info("Upload and process a PDF in Notes first to generate a summary.")
        return

    pdf_names = [doc["source"] for doc in indexed_docs]
    key_prefix = "split" if compact else "page"
    sel_col, btn_col = st.columns([2.3, 1.3], vertical_alignment="bottom")
    with sel_col:
        chosen_pdf = st.selectbox(
            "Select a PDF to summarize",
            options=pdf_names,
            key=f"sum_pdf_{key_prefix}",
        )
    with btn_col:
        summarize_clicked = st.button(
            "Summarize",
            type="primary",
            key=f"sum_btn_{key_prefix}",
            use_container_width=True,
        )

    if summarize_clicked:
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
        st.divider()
        st.markdown(
            f"<div style='margin-bottom:0.55rem;'>"
            f"<strong style='font-size:1.05rem;color:#0F172A;'>Your Notes — Quick Summary</strong><br>"
            f"{_badge_html(f'Source: {st.session_state.summary_source}', 'indigo')}"
            f"</div>"
            "<div style='font-weight:600;color:#1E293B;margin-bottom:0.35rem;'>Key Concepts</div>",
            unsafe_allow_html=True,
        )
        for bullet in st.session_state.summary_bullets:
            st.markdown(f"- {bullet}")
    else:
        st.caption("Select a PDF and click Summarize to view Key Concepts.")


def _render_quiz_page(
    vector_store: Any,
    indexed_docs: list[dict[str, Any]],
    selected_source: str | None,
) -> None:
    """Render Quiz (2x2 option grid) alongside Summarize Quick Summary."""
    quiz_col, sum_col = st.columns([1.3, 1], gap="medium")

    with quiz_col:
        head_col, action_col = st.columns([2.6, 1.3], vertical_alignment="center")
        with head_col:
            st.subheader("Quiz — Test Your Knowledge")
            st.caption("5 multiple-choice questions grounded strictly in your notes.")
        with action_col:
            generate_clicked = st.button(
                "Generate Quiz",
                type="primary",
                use_container_width=True,
            )

        scope_label = selected_source or "All uploaded PDFs"
        st.markdown(
            _badge_html(f"Scope: {scope_label}", "indigo"), unsafe_allow_html=True
        )
        st.write("")

        if generate_clicked:
            if not indexed_docs or vector_store is None:
                st.warning(
                    "Please upload and process PDF notes before generating a quiz."
                )
            else:
                with st.spinner("Creating 5 quiz questions from your notes..."):
                    try:
                        st.session_state.quiz_questions = generate_quiz(
                            vector_store=vector_store,
                            selected_source=selected_source,
                        )
                        st.session_state.quiz_answers = {}
                        st.session_state.quiz_submitted = False
                    except (ValueError, VectorStoreError, QuizServiceError) as exc:
                        st.error(str(exc))

        questions = st.session_state.quiz_questions
        if not questions:
            with st.container(border=True):
                st.caption("Click Generate Quiz to start a 5-question check.")
        else:
            for idx, item in enumerate(questions):
                with st.container(border=True):
                    st.markdown(f"**Q{idx + 1}. {item['question']}**")
                    selected_key = st.session_state.quiz_answers.get(idx, "")
                    correct_key = item["correct_answer"]

                    if not st.session_state.quiz_submitted:
                        for row_keys in (("A", "B"), ("C", "D")):
                            oc1, oc2 = st.columns(2)
                            for col, key in zip((oc1, oc2), row_keys, strict=True):
                                label = f"{key}. {item['options'][key]}"
                                with col:
                                    if st.button(
                                        label,
                                        key=f"quiz_opt_{idx}_{key}",
                                        type="primary"
                                        if selected_key == key
                                        else "secondary",
                                        use_container_width=True,
                                    ):
                                        st.session_state.quiz_answers[idx] = key
                                        st.rerun()
                    else:
                        for row_keys in (("A", "B"), ("C", "D")):
                            oc1, oc2 = st.columns(2)
                            for col, key in zip((oc1, oc2), row_keys, strict=True):
                                opt_cls = "sb-quiz-opt"
                                badge = ""
                                if key == correct_key:
                                    opt_cls += " correct"
                                    badge = "<span>&#10003;</span>"
                                elif (
                                    key == selected_key and selected_key != correct_key
                                ):
                                    opt_cls += " incorrect"
                                    badge = "<span>&#10005;</span>"
                                text = html.escape(f"{key}. {item['options'][key]}")
                                col.markdown(
                                    f"<div class='{opt_cls}'><span>{text}</span>{badge}</div>",
                                    unsafe_allow_html=True,
                                )

                        st.markdown(
                            _badge_html(
                                f"Source: {item['source']} · Page {item['page']}",
                                "indigo",
                            ),
                            unsafe_allow_html=True,
                        )
                        st.caption(f"Explanation: {item['explanation']}")

            if not st.session_state.quiz_submitted:
                if st.button("Submit Quiz", type="primary", use_container_width=True):
                    st.session_state.quiz_submitted = True
                    st.rerun()
            else:
                score = sum(
                    1
                    for idx, item in enumerate(questions)
                    if st.session_state.quiz_answers.get(idx) == item["correct_answer"]
                )
                st.success(f"Score: {score} / {len(questions)}")

    with sum_col, st.container(border=True):
        _render_summary_card(vector_store, indexed_docs, compact=True)


def _render_summary_page(
    vector_store: Any,
    indexed_docs: list[dict[str, Any]],
) -> None:
    """Render the dedicated Summarize page."""
    with st.container(border=True):
        _render_summary_card(vector_store, indexed_docs, compact=False)


def _render_pyq_page(
    pyq_store: Any,
    stored_pyqs: list[dict[str, Any]],
    all_questions: list[dict[str, Any]],
) -> None:
    """Render the exact PYQ Analyzer page (File Upload, Analytics table, Top 5 Topics — no graphs)."""
    head_col, btn_col = st.columns([3.6, 1.4], vertical_alignment="center")
    with head_col:
        _page_header(
            "PYQ Analyzer",
            "Discover important topics from previous year papers.",
        )
    with btn_col:
        topics_clicked = st.button(
            "Show Important Topics",
            type="primary",
            key="show_important_topics_btn",
            use_container_width=True,
        )

    if pyq_store is None:
        with st.container(border=True):
            st.info("Add your GOOGLE_API_KEY to .env to upload and analyze PYQ papers.")
        return

    if topics_clicked:
        try:
            st.session_state.pyq_topic_analysis = analyze_important_topics(pyq_store)
        except (ValueError, VectorStoreError) as exc:
            st.session_state.pyq_topic_analysis = None
            st.info(str(exc))

    with st.container(border=True):
        st.subheader("File Upload")
        st.caption(
            "Upload a Previous Year Question paper PDF with a 4-digit year in the "
            "filename (for example: ML_2023.pdf)."
        )
        up_col, proc_col = st.columns([3, 1.3], vertical_alignment="bottom")
        with up_col:
            pyq_file = st.file_uploader(
                "Choose a PYQ PDF",
                type=["pdf"],
                accept_multiple_files=False,
                key="pyq_pdf_uploader",
            )
        with proc_col:
            process_clicked = st.button(
                "Process PYQ PDF",
                type="primary",
                key="process_pyq_btn",
                use_container_width=True,
            )

        if process_clicked:
            if pyq_file is None:
                st.session_state.pyq_upload_notice = (
                    "warning",
                    "Please upload a PYQ PDF file first.",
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
                            _cached_indexed_pyq_files.clear()
                            _cached_stored_pyq_questions.clear()
                            stored_pyqs = _cached_indexed_pyq_files(pyq_store)
                            all_questions = _cached_stored_pyq_questions(pyq_store)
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

        if stored_pyqs:
            for item in stored_pyqs:
                st.markdown(
                    _doc_row_html(
                        item["source_file"],
                        f"Year {item['year']} · {item['question_count']} questions extracted",
                    ),
                    unsafe_allow_html=True,
                )

    analysis = st.session_state.pyq_topic_analysis
    if analysis:
        st.write("")
        with st.container(border=True):
            st.subheader("Top 5 Important Topics")
            st.caption("Focus on these 5 topics first.")
            st.dataframe(
                analysis["top_topics"],
                use_container_width=True,
                hide_index=True,
            )
            st.caption(
                "Note: Topic frequency is a revision indicator from your uploaded "
                "PYQs, not a guarantee of future examination questions."
            )
            with st.expander("All Extracted Topics"):
                st.dataframe(
                    analysis["all_topics"],
                    use_container_width=True,
                    hide_index=True,
                )

    st.write("")
    with st.container(border=True):
        st.subheader("Analytics")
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


def _render_similar_questions_page(
    notes_store: Any,
    pyq_store: Any,
    all_questions: list[dict[str, Any]],
) -> None:
    """Render the dedicated Similar Questions screen from the video."""
    _page_header(
        "Similar Questions",
        "Generate grounded practice variations from a PYQ or manual topic.",
    )

    if pyq_store is None:
        with st.container(border=True):
            st.info("Add your GOOGLE_API_KEY to .env to use Similar Questions.")
        return

    with st.container(border=True):
        pyq_options: dict[str, dict[str, Any] | None] = {
            "-- Enter topic manually --": None
        }
        for idx, q in enumerate(all_questions, start=1):
            label = f"{idx}. [{q['year']}] {q['question'][:80]}"
            pyq_options[label] = q

        c1, c2 = st.columns(2)
        with c1:
            chosen_pyq_label = st.selectbox(
                "Selected PYQ",
                options=list(pyq_options.keys()),
                key="pyq_similar_select",
            )
        with c2:
            manual_topic = st.text_input(
                "Or enter a topic manually",
                placeholder="e.g., XGBoost",
                key="pyq_manual_topic_input",
            )

        if st.button(
            "Give Similar Questions",
            type="primary",
            key="give_similar_btn",
        ):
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
        with st.container(border=True):
            q_col, btn_col = st.columns([4, 1], vertical_alignment="center")
            with q_col:
                st.markdown(f"**{idx + 1}. {sim_q['question']}**")
                st.markdown(
                    _badge_html(f"Topic: {sim_q['topic']}", "violet")
                    + _badge_html(f"{sim_q['marks']} Marks", "mint"),
                    unsafe_allow_html=True,
                )
            with btn_col:
                if st.button(
                    "Show Hint",
                    key=f"show_hint_btn_{idx}",
                    use_container_width=True,
                ):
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


def _render_chapter_practice_page(notes_store: Any, pyq_store: Any) -> None:
    """Render the dedicated Chapter-wise Practice screen from the video."""
    _page_header(
        "Chapter-wise Practice",
        "Generate targeted 5-question practice sets by chapter.",
    )

    if pyq_store is None:
        with st.container(border=True):
            st.info("Add your GOOGLE_API_KEY to .env to use Chapter-wise Practice.")
        return

    with st.container(border=True):
        try:
            chapters = get_available_chapters(pyq_store)
        except VectorStoreError as exc:
            st.error(str(exc))
            chapters = []

        if not chapters:
            st.caption(
                "No chapters identified yet. Upload PYQ papers with chapter tags first."
            )
            return

        sel_col, btn_col = st.columns([3, 1.5], vertical_alignment="bottom")
        with sel_col:
            selected_chapter = st.selectbox(
                "Select a Chapter",
                options=chapters,
                key="pyq_chapter_select",
            )
        with btn_col:
            if st.button(
                "Generate Practice Set",
                type="primary",
                key="generate_practice_btn",
                use_container_width=True,
            ):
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
            f"#### Chapter {st.session_state.pyq_practice_chapter} — Practice Set"
        )
        for idx, pq in enumerate(st.session_state.pyq_practice_questions, start=1):
            with st.container(border=True):
                q_col, tag_col = st.columns([3.5, 1.5], vertical_alignment="center")
                with q_col:
                    st.markdown(f"**{idx}. {pq['question']}**")
                    st.markdown(
                        _badge_html(f"Topic: {pq['topic']}", "violet"),
                        unsafe_allow_html=True,
                    )
                with tag_col:
                    st.markdown(
                        _badge_html(f"{pq['marks']} Marks", "mint")
                        + _badge_html(
                            str(pq["difficulty"]),
                            _difficulty_variant(str(pq["difficulty"])),
                        ),
                        unsafe_allow_html=True,
                    )


def main() -> None:
    """Run the Study Buddy Streamlit application."""
    st.markdown(_CUSTOM_CSS, unsafe_allow_html=True)
    _init_session_state()

    if not is_api_key_configured():
        st.info(
            "GOOGLE_API_KEY is not configured yet. Add your key to the .env file "
            "and refresh this page to process PDFs and ask questions."
        )

    vector_store: Any = None
    try:
        vector_store = _load_vector_store()
    except VectorStoreError as exc:
        st.error(str(exc))

    indexed_docs: list[dict[str, Any]] = []
    if vector_store is not None:
        try:
            indexed_docs = _cached_indexed_documents(vector_store)
        except VectorStoreError as exc:
            st.sidebar.error(str(exc))

    selected_source = _render_sidebar(indexed_docs)

    active_page = st.session_state.active_page
    pyq_pages = {
        "Dashboard",
        "PYQ Analyzer",
        "Similar Questions",
        "Chapter-wise Practice",
    }
    pyq_store: Any = None
    stored_pyqs: list[dict[str, Any]] = []
    all_pyq_questions: list[dict[str, Any]] = []
    if active_page in pyq_pages:
        try:
            pyq_store = _load_pyq_store()
            if pyq_store is not None:
                if active_page in {"Dashboard", "PYQ Analyzer"}:
                    stored_pyqs = _cached_indexed_pyq_files(pyq_store)
                if active_page in {"Dashboard", "PYQ Analyzer", "Similar Questions"}:
                    all_pyq_questions = _cached_stored_pyq_questions(pyq_store)
        except VectorStoreError as exc:
            st.error(str(exc))
    if active_page == "Dashboard":
        _render_dashboard_page(indexed_docs, stored_pyqs, all_pyq_questions)
    elif active_page == "Notes":
        _render_notes_page(vector_store, indexed_docs, selected_source)
    elif active_page == "AI Chat":
        _render_chat_page(vector_store, indexed_docs, selected_source)
    elif active_page == "Quiz":
        _render_quiz_page(vector_store, indexed_docs, selected_source)
    elif active_page == "Summarize":
        _render_summary_page(vector_store, indexed_docs)
    elif active_page == "PYQ Analyzer":
        _render_pyq_page(pyq_store, stored_pyqs, all_pyq_questions)
    elif active_page == "Similar Questions":
        _render_similar_questions_page(vector_store, pyq_store, all_pyq_questions)
    elif active_page == "Chapter-wise Practice":
        _render_chapter_practice_page(vector_store, pyq_store)


if __name__ == "__main__":
    main()
