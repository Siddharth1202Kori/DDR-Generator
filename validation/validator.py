"""
validation/validator.py — Runs all validation checks, returns validation report.
"""

from utils.logger import get_logger

logger = get_logger(__name__)


def validate_merged_report(merged_report: dict) -> dict:
    """
    Validate the merged report for completeness.

    Returns a validation report dict listing missing fields,
    failed parses, and low-confidence matches.
    """
    validation = {
        "missing_property_fields": [],
        "areas_without_observations": [],
        "failed_thermal_readings": [],
        "low_confidence_matches": [],
        "warnings": [],
    }

    # Check property info
    prop = merged_report.get("property_info", {})
    for field in ["type", "floors", "age_years", "inspection_date",
                   "inspected_by", "previous_audit", "previous_repairs"]:
        if prop.get(field) is None:
            validation["missing_property_fields"].append(field)

    # Check areas
    for area in merged_report.get("areas", []):
        name = area.get("area_name", "Unknown")
        insp = area.get("inspection_data", {})
        neg_issues = insp.get("negative_side", {}).get("issues", [])
        if not neg_issues:
            validation["areas_without_observations"].append(name)

        if area.get("match_confidence") == "LOW":
            validation["low_confidence_matches"].append(name)

        for r in area.get("thermal_data", {}).get("thermal_readings", []):
            if r.get("parse_status") == "FAILED":
                validation["failed_thermal_readings"].append(r.get("reading_id"))

    logger.info(
        f"Validation: {len(validation['missing_property_fields'])} missing fields, "
        f"{len(validation['failed_thermal_readings'])} failed readings, "
        f"{len(validation['low_confidence_matches'])} low confidence matches"
    )
    return validation
