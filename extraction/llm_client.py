"""
extraction/llm_client.py — Mistral API wrapper with retry logic, JSON parsing, fallback.

Uses Mistral Large (free tier) via the mistralai Python SDK.
Handles:
  - Exponential backoff retries (max 3 attempts)
  - JSON enforcement: strips markdown fences, retries on invalid JSON
  - Token management: splits long texts into chunks
"""

import json
import time
import re
from groq import Groq

from config.settings import GROQ_API_KEY, LLM_MODEL, LLM_MAX_RETRIES, LLM_RETRY_BACKOFF_BASE
from utils.logger import get_logger
from utils.json_utils import safe_json_parse

logger = get_logger(__name__)

# Initialize Groq client
_client = None


def get_client() -> Groq:
    """Get or create the Groq client singleton."""
    global _client
    if _client is None:
        if not GROQ_API_KEY:
            raise ValueError("GROQ_API_KEY is not set in environment.")
        _client = Groq(api_key=GROQ_API_KEY)
        logger.info(f"Groq client initialized. Model: {LLM_MODEL}")
    return _client


def call_llm(
    prompt: str,
    system_prompt: str = None,
    expect_json: bool = True,
    max_tokens: int = 4000,
    temperature: float = 0.0,
) -> dict | str:
    """
    Call Groq LLM with retry logic and JSON enforcement.

    Args:
        prompt: The user message / main prompt.
        system_prompt: Optional system message.
        expect_json: If True, parse response as JSON and retry on failure.
        max_tokens: Max tokens in response.
        temperature: Sampling temperature (low = more deterministic).

    Returns:
        Parsed dict/list if expect_json=True, raw string otherwise.

    Raises:
        RuntimeError: If all retries fail.
    """
    client = get_client()

    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    last_error = None
    raw_response = None

    for attempt in range(1, LLM_MAX_RETRIES + 1):
        try:
            backoff = LLM_RETRY_BACKOFF_BASE ** (attempt - 1) if attempt > 1 else 0
            if backoff > 0:
                logger.info(f"Retry {attempt}/{LLM_MAX_RETRIES} after {backoff}s backoff...")
                time.sleep(backoff)

            logger.debug(f"LLM call attempt {attempt}: {len(prompt)} chars prompt")

            response = client.chat.completions.create(
                model=LLM_MODEL,
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature,
            )

            raw_response = response.choices[0].message.content
            logger.debug(f"LLM response: {len(raw_response)} chars")

            if not expect_json:
                time.sleep(1.5)
                return raw_response

            # ── JSON Parsing ──
            parsed = safe_json_parse(raw_response)
            if parsed is not None:
                time.sleep(1.5)
                return parsed

            # JSON parse failed — try asking LLM to fix it
            logger.warning(f"Attempt {attempt}: Invalid JSON response. Asking LLM to fix...")
            fix_messages = [
                {"role": "system", "content": "You are a JSON repair tool. Return ONLY valid JSON, no markdown, no explanation."},
                {"role": "user", "content": f"The following is invalid JSON. Fix it and return ONLY the corrected JSON:\n\n{raw_response}"},
            ]

            fix_response = client.chat.completions.create(
                model=LLM_MODEL,
                messages=fix_messages,
                max_tokens=max_tokens,
                temperature=0.0,
            )

            fixed_raw = fix_response.choices[0].message.content
            parsed = safe_json_parse(fixed_raw)
            if parsed is not None:
                logger.info("JSON repair succeeded.")
                time.sleep(1.5)
                return parsed

            last_error = f"JSON parsing failed even after repair attempt"
            logger.warning(f"Attempt {attempt}: {last_error}")

        except Exception as e:
            last_error = str(e)
            logger.warning(f"Attempt {attempt}: API call failed — {e}")

    # All retries exhausted
    error_msg = f"LLM call failed after {LLM_MAX_RETRIES} attempts. Last error: {last_error}"
    if raw_response:
        logger.error(f"Last raw response (for debugging):\n{raw_response[:500]}")
    raise RuntimeError(error_msg)


def call_llm_chunked(
    text_chunks: list,
    prompt_template: str,
    system_prompt: str = None,
    expect_json: bool = True,
    merge_key: str = None,
) -> dict | list:
    """
    Call LLM on multiple text chunks and merge the results.

    Used when the input text is too long for a single API call.

    Args:
        text_chunks: List of text strings, each fitting within token limits.
        prompt_template: Template string with {text} placeholder.
        system_prompt: Optional system prompt.
        expect_json: Whether to expect JSON responses.
        merge_key: If set, merge results under this key (for arrays).

    Returns:
        Merged dict or list of results.
    """
    results = []

    for i, chunk in enumerate(text_chunks):
        logger.info(f"Processing chunk {i + 1}/{len(text_chunks)} ({len(chunk)} chars)")
        prompt = prompt_template.replace("{text}", chunk)
        result = call_llm(
            prompt=prompt,
            system_prompt=system_prompt,
            expect_json=expect_json,
        )
        results.append(result)

    if not results:
        return {} if expect_json else ""

    if len(results) == 1:
        return results[0]

    # Merge results
    if merge_key and all(isinstance(r, dict) for r in results):
        merged = results[0].copy()
        for r in results[1:]:
            if merge_key in r and isinstance(r[merge_key], list):
                if merge_key not in merged:
                    merged[merge_key] = []
                merged[merge_key].extend(r[merge_key])
        return merged

    # Default: return list of results
    return results


def estimate_tokens(text: str) -> int:
    """Rough token estimate: ~4 chars per token for English text."""
    return len(text) // 4


def split_text_by_sections(text: str, max_tokens: int = 12000) -> list:
    """
    Split text into chunks by section headers, each within token limits.

    Looks for patterns like "Impacted Area", "Section", numbered headers.
    """
    max_chars = max_tokens * 4  # rough estimate

    if len(text) <= max_chars:
        return [text]

    # Try splitting on section headers
    section_pattern = re.compile(
        r'\n(?=(?:Impacted Area|Area|Section|Point)\s*\d+)',
        re.IGNORECASE,
    )
    sections = section_pattern.split(text)

    if len(sections) <= 1:
        # Fallback: split by double newlines
        paragraphs = text.split("\n\n")
        chunks = []
        current = ""
        for para in paragraphs:
            if len(current) + len(para) > max_chars:
                if current:
                    chunks.append(current)
                current = para
            else:
                current += "\n\n" + para if current else para
        if current:
            chunks.append(current)
        return chunks

    # Group sections into chunks that fit within limits
    chunks = []
    current = ""
    for section in sections:
        if len(current) + len(section) > max_chars:
            if current:
                chunks.append(current)
            current = section
        else:
            current += section
    if current:
        chunks.append(current)

    logger.info(f"Split text into {len(chunks)} chunks (from {len(text)} chars)")
    return chunks
