"""
utils/text_utils.py — Clean extracted text, normalize area names, strip artifacts.
"""

import re
from config.constants import normalize_area_name


def clean_extracted_text(text: str) -> str:
    """
    Clean raw text extracted from PDF.

    Removes:
      - Excessive whitespace / blank lines
      - Common PDF artifacts (form feed chars, null bytes)
      - Leading/trailing whitespace per line
    """
    if not text:
        return ""

    # Remove null bytes and form feeds
    text = text.replace("\x00", "").replace("\x0c", "\n")

    # Collapse multiple blank lines into max 2
    text = re.sub(r'\n{3,}', '\n\n', text)

    # Strip leading/trailing whitespace per line
    lines = [line.strip() for line in text.split("\n")]
    text = "\n".join(lines)

    # Remove leading/trailing whitespace from entire text
    return text.strip()


def normalize_area_names_in_text(text: str) -> str:
    """
    Replace known area abbreviations in text with their full names.
    """
    # Sort by length (longest first) to avoid partial matches
    from config.constants import AREA_NAME_ALIASES
    sorted_aliases = sorted(AREA_NAME_ALIASES.keys(), key=len, reverse=True)

    for alias in sorted_aliases:
        # Word-boundary match to avoid replacing partial words
        pattern = re.compile(r'\b' + re.escape(alias) + r'\b', re.IGNORECASE)
        text = pattern.sub(AREA_NAME_ALIASES[alias], text)

    return text


def extract_photo_references(text: str) -> list:
    """
    Extract all photo/image number references from text.

    Returns list of ints: [1, 2, 42, ...]
    """
    matches = re.findall(r'(?:Photo|Image)\s+(\d+)', text, re.IGNORECASE)
    return [int(m) for m in matches]


def truncate_for_logging(text: str, max_len: int = 200) -> str:
    """Truncate text for log output."""
    if len(text) <= max_len:
        return text
    return text[:max_len] + f"... ({len(text)} total chars)"
