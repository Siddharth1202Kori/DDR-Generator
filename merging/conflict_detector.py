"""
merging/conflict_detector.py — Detects contradictions between inspection and thermal data.

Runs all conflict rules from validation/conflict_rules.py against each area
and returns a list of detected conflicts.
"""

from validation.conflict_rules import check_rule_1, check_rule_2, check_rule_3, check_rule_4
from utils.logger import get_logger, log_stage_start, log_stage_end

logger = get_logger(__name__)


def detect_conflicts(merged_areas: list, inspection_data: dict) -> list:
    """
    Run all conflict detection rules against merged area data.

    Args:
        merged_areas: List of area dicts with both inspection and thermal data.
        inspection_data: Full inspection extraction result.

    Returns:
        List of conflict dicts.
    """
    log_stage_start("3.3 Conflict Detection", {
        "areas_to_check": len(merged_areas),
    })

    all_conflicts = []

    for area in merged_areas:
        area_name = area.get("area_name", "Unknown")
        inspection_area = area.get("inspection_data", {})
        thermal_area = area.get("thermal_data", {})

        # Run Rules 1-3 (inspection vs thermal)
        for rule_fn in [check_rule_1, check_rule_2, check_rule_3]:
            conflict = rule_fn(area_name, inspection_area, thermal_area)
            if conflict:
                all_conflicts.append(conflict)
                logger.warning(
                    f"CONFLICT DETECTED — {area_name}: "
                    f"{conflict['rule_triggered']} — {conflict['conflict_description'][:80]}..."
                )

        # Run Rule 4 (cross-checklist consistency)
        conflict = check_rule_4(area_name, inspection_area, merged_areas)
        if conflict:
            all_conflicts.append(conflict)
            logger.warning(
                f"CONFLICT DETECTED — {area_name}: "
                f"{conflict['rule_triggered']} — {conflict['conflict_description'][:80]}..."
            )

    log_stage_end("3.3 Conflict Detection", {
        "total_conflicts": len(all_conflicts),
        "rules_triggered": list(set(c["rule_triggered"] for c in all_conflicts)),
    })

    return all_conflicts
