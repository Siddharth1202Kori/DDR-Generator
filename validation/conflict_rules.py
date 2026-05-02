"""
validation/conflict_rules.py — Rule definitions for conflict detection.

Each rule checks for contradictions between inspection observations
and thermal data. Rules return conflict dicts when triggered.
"""

from utils.logger import get_logger

logger = get_logger(__name__)


def check_rule_1(area_name: str, inspection_data: dict, thermal_data: dict) -> dict | None:
    """
    Rule 1: Inspection says 'no leakage' AND thermal delta_t >= 4.0
    → Conflict: Hidden moisture not visible to inspection
    """
    neg_desc = inspection_data.get("negative_side", {}).get("description", "").lower()
    neg_issues = " ".join(inspection_data.get("negative_side", {}).get("issues", [])).lower()
    all_text = neg_desc + " " + neg_issues

    no_leakage_indicators = ["no leakage", "no visible", "dry", "no dampness", "no seepage"]
    has_no_leakage = any(ind in all_text for ind in no_leakage_indicators)

    max_delta = 0
    readings = thermal_data.get("thermal_readings", [])
    for r in readings:
        if r.get("delta_t") and r["delta_t"] > max_delta:
            max_delta = r["delta_t"]

    if has_no_leakage and max_delta >= 4.0:
        return {
            "area": area_name,
            "rule_triggered": "Rule 1",
            "conflict_description": (
                f"Visual inspection indicated no leakage/dampness, but thermal imaging "
                f"shows ΔT of {max_delta}°C suggesting hidden moisture ingress."
            ),
            "recommendation": "Conduct further invasive investigation to confirm subsurface moisture.",
        }
    return None


def check_rule_2(area_name: str, inspection_data: dict, thermal_data: dict) -> dict | None:
    """
    Rule 2: Inspection says 'All time' leakage AND thermal severity is LOW
    → Conflict: Reported constant leakage inconsistent with thermal data
    """
    neg_desc = inspection_data.get("negative_side", {}).get("description", "").lower()
    neg_issues = " ".join(inspection_data.get("negative_side", {}).get("issues", [])).lower()
    checklist = str(inspection_data.get("checklist_findings", {})).lower()
    all_text = neg_desc + " " + neg_issues + " " + checklist

    has_alltime = "all time" in all_text or "continuous" in all_text or "constant" in all_text

    readings = thermal_data.get("thermal_readings", [])
    all_low = all(r.get("severity") == "LOW" for r in readings) if readings else False

    if has_alltime and all_low and readings:
        return {
            "area": area_name,
            "rule_triggered": "Rule 2",
            "conflict_description": (
                f"Inspection reports continuous/all-time leakage, but thermal data "
                f"shows LOW severity (all ΔT < 3°C). The reported continuous leakage "
                f"is inconsistent with thermal findings."
            ),
            "recommendation": (
                "Re-evaluate timing of leakage. Consider whether the leakage "
                "has recently stopped or if thermal imaging was conducted during a dry period."
            ),
        }
    return None


def check_rule_3(area_name: str, inspection_data: dict, thermal_data: dict) -> dict | None:
    """
    Rule 3: No visible tile breakage BUT positive side shows 'hollowness'
    AND thermal delta_t >= 5.0
    → Warning: Subsurface damage likely
    """
    pos_issues = " ".join(inspection_data.get("positive_side", {}).get("issues", [])).lower()
    has_hollowness = "hollow" in pos_issues or "hollowness" in pos_issues

    checklist = inspection_data.get("checklist_findings", {})
    tile_ok = not any(
        "broken" in str(v).lower() or "crack" in str(v).lower()
        for v in checklist.values()
        if isinstance(v, (str, bool))
    )

    max_delta = 0
    readings = thermal_data.get("thermal_readings", [])
    for r in readings:
        if r.get("delta_t") and r["delta_t"] > max_delta:
            max_delta = r["delta_t"]

    if has_hollowness and tile_ok and max_delta >= 5.0:
        return {
            "area": area_name,
            "rule_triggered": "Rule 3",
            "conflict_description": (
                f"No visible tile breakage reported, but positive side shows hollowness "
                f"and thermal ΔT is {max_delta}°C. Subsurface damage likely despite "
                f"intact surface tiles."
            ),
            "recommendation": (
                "Remove a sample tile for subsurface inspection. "
                "Waterproofing membrane may have failed beneath tiles."
            ),
        }
    return None


def check_rule_4(area_name: str, inspection_data: dict, all_areas: list) -> dict | None:
    """
    Rule 4: Same area appears in multiple checklists with different leakage timings
    → Conflict: Inconsistent leakage timing recorded
    """
    checklist = inspection_data.get("checklist_findings", {})
    timings = set()

    for section_name, findings in checklist.items():
        if isinstance(findings, dict):
            timing = findings.get("leakage_timing", "")
            if timing:
                timings.add(timing.lower().strip())

    if len(timings) > 1:
        return {
            "area": area_name,
            "rule_triggered": "Rule 4",
            "conflict_description": (
                f"Inconsistent leakage timing recorded for this area: "
                f"{', '.join(timings)}. Different checklist sections report "
                f"different leakage patterns."
            ),
            "recommendation": "Clarify actual leakage pattern with on-site re-inspection.",
        }
    return None


ALL_RULES = [check_rule_1, check_rule_2, check_rule_3]
# Rule 4 has different signature, handled separately in conflict_detector
