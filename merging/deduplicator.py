"""
merging/deduplicator.py — Removes duplicate observations across inspection + thermal.

Uses rapidfuzz for fuzzy string matching (threshold 85%).
Keeps the LONGER, more descriptive version of a duplicate pair.
"""

import re
from rapidfuzz import fuzz

from utils.logger import get_logger

logger = get_logger(__name__)

FUZZY_THRESHOLD = 85  # percent similarity


def deduplicate_issues(issues: list) -> list:
    """
    Remove near-duplicate issue strings using fuzzy matching.

    Args:
        issues: List of issue description strings.

    Returns:
        Deduplicated list, keeping the longer version of duplicates.
    """
    if not issues or len(issues) <= 1:
        return issues

    # Normalize for comparison
    normalized = [_normalize(s) for s in issues]
    kept = []
    dropped_indices = set()

    for i in range(len(issues)):
        if i in dropped_indices:
            continue

        best_version = issues[i]

        for j in range(i + 1, len(issues)):
            if j in dropped_indices:
                continue

            similarity = fuzz.ratio(normalized[i], normalized[j])

            if similarity >= FUZZY_THRESHOLD:
                # Keep the longer version
                if len(issues[j]) > len(best_version):
                    best_version = issues[j]
                dropped_indices.add(j)
                logger.debug(
                    f"Dedup: '{issues[i][:50]}...' ≈ '{issues[j][:50]}...' "
                    f"({similarity}% similar)"
                )

        kept.append(best_version)

    if len(issues) != len(kept):
        logger.info(
            f"Deduplicated: {len(issues)} issues → {len(kept)} "
            f"({len(issues) - len(kept)} duplicates removed)"
        )

    return kept


def deduplicate_area_issues(area_data: dict) -> dict:
    """
    Deduplicate issues within a single area's observations.

    Collects issues from negative_side, positive_side, and checklist,
    deduplicates, and returns cleaned area data.
    """
    neg_issues = area_data.get("negative_side", {}).get("issues", [])
    pos_issues = area_data.get("positive_side", {}).get("issues", [])

    # Deduplicate within each side
    area_data.setdefault("negative_side", {})["issues"] = deduplicate_issues(neg_issues)
    area_data.setdefault("positive_side", {})["issues"] = deduplicate_issues(pos_issues)

    # Cross-deduplicate: if same issue in both sides, keep in negative only
    neg_normalized = {_normalize(s): s for s in area_data["negative_side"]["issues"]}
    cleaned_pos = []
    for issue in area_data["positive_side"]["issues"]:
        norm = _normalize(issue)
        is_dup = any(
            fuzz.ratio(norm, neg_norm) >= FUZZY_THRESHOLD
            for neg_norm in neg_normalized
        )
        if not is_dup:
            cleaned_pos.append(issue)
        else:
            logger.debug(f"Cross-dedup: removed '{issue[:50]}' from positive (exists in negative)")

    area_data["positive_side"]["issues"] = cleaned_pos
    return area_data


def _normalize(text: str) -> str:
    """Normalize text for comparison: lowercase, strip punctuation and whitespace."""
    text = text.lower().strip()
    text = re.sub(r'[^\w\s]', '', text)
    text = re.sub(r'\s+', ' ', text)
    return text
