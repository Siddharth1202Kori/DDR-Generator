"""
utils/json_utils.py — Safe JSON parse, fix malformed JSON, get nested keys safely.
"""

import json
import re

from utils.logger import get_logger

logger = get_logger(__name__)


def safe_json_parse(text: str) -> dict | list | None:
    """
    Attempt to parse JSON from text that may contain markdown fences
    or other LLM artifacts.

    Tries multiple strategies:
      1. Direct parse
      2. Strip markdown code fences
      3. Find first { ... } or [ ... ] block
    
    Returns parsed dict/list or None if all fail.
    """
    if not text:
        return None

    # Strategy 1: Direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Strategy 2: Strip markdown fences ```json ... ```
    stripped = re.sub(r'^```(?:json)?\s*\n?', '', text.strip(), flags=re.MULTILINE)
    stripped = re.sub(r'\n?```\s*$', '', stripped.strip(), flags=re.MULTILINE)
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        pass

    # Strategy 3: Find the first JSON object or array
    for pattern in [r'(\{[\s\S]*\})', r'(\[[\s\S]*\])']:
        match = re.search(pattern, text)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                continue

    logger.warning(f"All JSON parse strategies failed. Raw text: {text[:200]}...")
    return None


def get_nested(data: dict, *keys, default=None):
    """
    Safely get a nested key from a dict.

    Usage: get_nested(data, "property_info", "type", default="Unknown")
    """
    current = data
    for key in keys:
        if isinstance(current, dict):
            current = current.get(key, default)
        elif isinstance(current, list) and isinstance(key, int):
            try:
                current = current[key]
            except IndexError:
                return default
        else:
            return default
    return current


def format_json(data: dict | list, indent: int = 2) -> str:
    """Format data as a readable JSON string."""
    return json.dumps(data, indent=indent, ensure_ascii=False)
