"""Text cleaning and input sanitization helpers."""

import re


def clean_text(text: str) -> str:
    """Normalize line endings and collapse excessive whitespace in extracted PDF text."""
    if not text:
        return ""

    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in normalized.split("\n")]
    collapsed = "\n".join(lines)
    collapsed = re.sub(r"\n{3,}", "\n\n", collapsed)
    return collapsed.strip()


def sanitize_question(question: str) -> str:
    """Trim whitespace and reject empty questions."""
    cleaned = clean_text(question)
    if not cleaned:
        raise ValueError("Please enter a question about your notes.")
    return cleaned
