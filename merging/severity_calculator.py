"""
merging/severity_calculator.py — Combines inspection signals + delta-T → severity.
"""

import re
from config.constants import (
    INSPECTION_SEVERITY_SCORES, THERMAL_SEVERITY_SCORES,
    CONFLICT_BONUS, get_final_severity_label,
)
from utils.logger import get_logger

logger = get_logger(__name__)


def calculate_severity(area_data: dict, has_conflict: bool = False) -> dict:
    inspection_score = 0.0
    thermal_score = 0.0
    key_evidence = []

    neg_issues = area_data.get("inspection_data", {}).get("negative_side", {}).get("issues", [])
    neg_desc = area_data.get("inspection_data", {}).get("negative_side", {}).get("description", "")
    all_text = " ".join(neg_issues + [neg_desc]).lower()

    if any(kw in all_text for kw in ["live leakage", "active leakage", "seepage"]):
        inspection_score += INSPECTION_SEVERITY_SCORES["live_leakage"]
        key_evidence.append("Live leakage/seepage observed")
    elif any(kw in all_text for kw in ["efflorescence", "salt deposit"]):
        inspection_score += INSPECTION_SEVERITY_SCORES["dampness_with_efflorescence"]
        key_evidence.append("Dampness with efflorescence")
    elif any(kw in all_text for kw in ["dampness", "damp", "moisture"]):
        if "mild" in all_text or "minor" in all_text:
            inspection_score += INSPECTION_SEVERITY_SCORES["mild_dampness"]
            key_evidence.append("Mild dampness observed")
        else:
            inspection_score += INSPECTION_SEVERITY_SCORES["dampness"]
            key_evidence.append("Dampness observed")

    thermal_readings = area_data.get("thermal_data", {}).get("thermal_readings", [])
    if thermal_readings:
        max_severity = "LOW"
        max_delta = 0
        for r in thermal_readings:
            dt = r.get("delta_t", 0) or 0
            if dt > max_delta:
                max_delta = dt
                max_severity = r.get("severity", "UNKNOWN")
        thermal_score += THERMAL_SEVERITY_SCORES.get(max_severity, 0)
        key_evidence.append(f"Thermal ΔT: {max_delta}°C ({max_severity})")
    else:
        key_evidence.append("No thermal data available")

    conflict_bonus = CONFLICT_BONUS if has_conflict else 0
    if has_conflict:
        key_evidence.append("Conflicting data between inspection and thermal")

    total = inspection_score + thermal_score + conflict_bonus
    return {
        "inspection_score": inspection_score,
        "thermal_score": thermal_score,
        "conflict_bonus": conflict_bonus,
        "total_score": total,
        "severity_label": get_final_severity_label(total),
        "key_evidence": key_evidence,
    }


def calculate_all_severities(merged_areas: list, conflicts: list) -> list:
    conflict_areas = set(c.get("area", "") for c in conflicts)
    for area in merged_areas:
        area_name = area.get("area_name", "Unknown")
        severity = calculate_severity(area, area_name in conflict_areas)
        area["severity"] = severity
        logger.info(f"Severity: {area_name} → {severity['total_score']} ({severity['severity_label']})")
    return merged_areas
