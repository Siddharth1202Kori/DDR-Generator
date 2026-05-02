"""
merging/merger.py — Orchestrates all merging steps, returns final merged JSON.
Saves merged_report.json to tmp/ as a checkpoint.
"""

from merging.area_matcher import match_areas
from merging.deduplicator import deduplicate_area_issues
from merging.conflict_detector import detect_conflicts
from merging.severity_calculator import calculate_all_severities
from utils.logger import get_logger, log_stage_start, log_stage_end
from utils.file_utils import save_json
from config.settings import TMP_DIR

logger = get_logger(__name__)


def merge_all(inspection_data: dict, thermal_readings: list,
              llm_area_mappings: list, caption_data: dict) -> dict:
    log_stage_start("STAGE 3: MERGING", {})

    inspection_areas = inspection_data.get("impacted_areas", [])
    # 3.1 Area Matching
    area_matches = match_areas(inspection_areas, thermal_readings, llm_area_mappings)

    # Build merged area objects
    merged_areas = []
    area_lookup = {a.get("area_name", ""): a for a in inspection_areas}

    for match in area_matches:
        area_name = match["area_name"]
        insp_area = area_lookup.get(area_name, {})

        merged = {
            "area_name": area_name,
            "area_id": match.get("area_id", 0),
            "inspection_data": insp_area,
            "thermal_data": {"thermal_readings": match.get("thermal_readings", [])},
            "match_confidence": match.get("confidence", "MEDIUM"),
        }
        # 3.2 Deduplication
        if insp_area:
            merged["inspection_data"] = deduplicate_area_issues(dict(insp_area))
        merged_areas.append(merged)

    # 3.3 Conflict Detection
    conflicts = detect_conflicts(merged_areas, inspection_data)

    # 3.4 Severity Calculation
    merged_areas = calculate_all_severities(merged_areas, conflicts)

    # Build final merged report
    merged_report = {
        "property_info": inspection_data.get("property_info", {}),
        "overall_score": inspection_data.get("overall_score"),
        "flagged_items_count": inspection_data.get("flagged_items_count"),
        "areas": merged_areas,
        "conflicts": conflicts,
        "summary_table": inspection_data.get("summary_table", []),
        "caption_map": caption_data.get("caption_map", {}),
        "unlabeled_images": caption_data.get("unlabeled_images", []),
    }

    # Save checkpoint
    save_json(merged_report, TMP_DIR / "merged_report.json")
    logger.info(f"Merged report saved to {TMP_DIR / 'merged_report.json'}")

    log_stage_end("STAGE 3: MERGING", {
        "areas": len(merged_areas),
        "conflicts": len(conflicts),
    })
    return merged_report
