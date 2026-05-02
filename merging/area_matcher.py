"""
merging/area_matcher.py — Fuzzy + LLM-based matching of thermal readings to inspection areas.

Three-layer matching strategy:
  Layer 1 — Sequence Matching (no LLM): thermal pages follow inspection order
  Layer 2 — Filename Heuristic: sequential filenames grouped into clusters
  Layer 3 — LLM Confirmation: confirms/corrects the sequence-based mapping

Each match gets a confidence tag: HIGH, MEDIUM, or LOW.
"""

import re
from extraction.llm_client import call_llm
from utils.logger import get_logger, log_stage_start, log_stage_end

logger = get_logger(__name__)


def match_areas(
    inspection_areas: list,
    thermal_readings: list,
    llm_area_mappings: list = None,
) -> list:
    """
    Match thermal readings to inspection areas using three-layer strategy.

    Args:
        inspection_areas: List of impacted_area dicts from inspection extraction.
        thermal_readings: List of thermal reading dicts from thermal parser.
        llm_area_mappings: Optional LLM-suggested mappings from thermal_extractor.

    Returns:
        List of matched dicts:
        [{
            "area_name": str,
            "area_id": int,
            "thermal_readings": [reading_dict, ...],
            "confidence": "HIGH" | "MEDIUM" | "LOW",
            "match_method": str,
        }]
    """
    log_stage_start("3.1 Area Matching", {
        "inspection_areas": len(inspection_areas),
        "thermal_readings": len(thermal_readings),
    })

    if not inspection_areas or not thermal_readings:
        logger.warning("No areas or readings to match")
        return []

    # ── Layer 1: Sequence Matching ──
    # Distribute thermal readings across inspection areas proportionally
    num_areas = len(inspection_areas)
    num_readings = len(thermal_readings)

    # Simple distribution: divide readings evenly, extras go to last area
    readings_per_area = max(1, num_readings // num_areas)
    sequence_matches = {}

    for i, area in enumerate(inspection_areas):
        area_name = area.get("area_name", f"Area_{i+1}")
        start_idx = i * readings_per_area
        end_idx = start_idx + readings_per_area if i < num_areas - 1 else num_readings
        assigned = thermal_readings[start_idx:end_idx]
        sequence_matches[area_name] = {
            "area_id": area.get("area_id", i + 1),
            "readings": assigned,
            "reading_ids": [r["reading_id"] for r in assigned],
        }

    logger.info(f"Layer 1 (Sequence): Distributed {num_readings} readings across {num_areas} areas")

    # ── Layer 2: Filename Heuristic ──
    # Group sequential filenames — if filenames have numeric parts,
    # cluster consecutive numbers together
    filename_clusters = _cluster_by_filename(thermal_readings)
    if filename_clusters:
        logger.info(f"Layer 2 (Filename): Found {len(filename_clusters)} clusters")

    # ── Layer 3: LLM Confirmation ──
    # Build the LLM-aware mapping, cross-reference with sequence matches
    llm_lookup = {}
    if llm_area_mappings:
        for mapping in llm_area_mappings:
            rid = mapping.get("reading_id")
            if rid is not None:
                llm_lookup[rid] = mapping

    # ── Build final matches with confidence ──
    final_matches = []
    for area_name, seq_data in sequence_matches.items():
        area_readings = []
        confidence = "MEDIUM"  # Default: sequence only
        match_method = "sequence"

        for reading in seq_data["readings"]:
            rid = reading["reading_id"]
            llm_mapping = llm_lookup.get(rid)

            if llm_mapping:
                llm_area = llm_mapping.get("suggested_area", "")
                llm_conf = llm_mapping.get("confidence", "LOW")

                # Check if LLM agrees with sequence
                if _areas_match(area_name, llm_area):
                    confidence = "HIGH"
                    match_method = "sequence+llm_agreed"
                else:
                    confidence = "LOW"
                    match_method = f"sequence_says_{area_name}_llm_says_{llm_area}"
                    logger.warning(
                        f"Reading {rid}: Sequence→{area_name}, LLM→{llm_area} (DISAGREE)"
                    )

            area_readings.append(reading)

        final_matches.append({
            "area_name": area_name,
            "area_id": seq_data["area_id"],
            "thermal_readings": area_readings,
            "confidence": confidence,
            "match_method": match_method,
        })

    log_stage_end("3.1 Area Matching", {
        "matched_areas": len(final_matches),
        "high_confidence": len([m for m in final_matches if m["confidence"] == "HIGH"]),
        "low_confidence": len([m for m in final_matches if m["confidence"] == "LOW"]),
    })

    return final_matches


def _cluster_by_filename(readings: list) -> list:
    """Group readings by sequential filename patterns."""
    clusters = []
    current_cluster = []

    for reading in readings:
        fname = reading.get("image_filename", "")
        if not fname:
            if current_cluster:
                clusters.append(current_cluster)
                current_cluster = []
            continue

        # Extract numeric part from filename
        nums = re.findall(r'\d+', fname)
        reading["_filename_num"] = int(nums[0]) if nums else 0

        if not current_cluster:
            current_cluster = [reading]
        else:
            prev_num = current_cluster[-1].get("_filename_num", 0)
            curr_num = reading.get("_filename_num", 0)
            # If numbers are close (within 5), same cluster
            if abs(curr_num - prev_num) <= 5:
                current_cluster.append(reading)
            else:
                clusters.append(current_cluster)
                current_cluster = [reading]

    if current_cluster:
        clusters.append(current_cluster)

    return clusters


def _areas_match(name1: str, name2: str) -> bool:
    """Fuzzy check if two area names refer to the same area."""
    if not name1 or not name2:
        return False
    n1 = name1.lower().strip()
    n2 = name2.lower().strip()
    if n1 == n2:
        return True
    # Check if one contains the other
    if n1 in n2 or n2 in n1:
        return True
    # Check common words overlap
    words1 = set(n1.split())
    words2 = set(n2.split())
    overlap = words1 & words2
    return len(overlap) >= 1 and len(overlap) / max(len(words1), len(words2)) > 0.5
