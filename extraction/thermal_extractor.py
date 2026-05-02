"""
extraction/thermal_extractor.py — Uses LLM ONLY to infer area names
for thermal readings. Numerical data is already extracted by regex.

The LLM's role here is limited: given thermal image filenames and
inspection area names, suggest which area each thermal reading
likely belongs to. This feeds into Phase 3 area matching.
"""

from extraction.llm_client import call_llm
from utils.logger import get_logger, log_stage_start, log_stage_end

logger = get_logger(__name__)

SYSTEM_PROMPT = """You are a building inspection analyst.
You are matching thermal imaging readings to inspection areas.
Return ONLY valid JSON — no markdown fences, no explanations."""

AREA_INFERENCE_PROMPT = """Given these thermal image filenames (from a thermal inspection report)
and these inspection area names, suggest which area each thermal reading likely belongs to.

THERMAL READINGS:
{thermal_readings}

INSPECTION AREAS:
{inspection_areas}

Consider:
- The thermal readings are typically in the same order as the inspection areas
- Filenames are sequential (images taken close together likely belong to the same area)
- Some areas may have multiple thermal readings
- Some thermal readings may not match any inspection area

Return JSON:
{{
  "area_mappings": [
    {{
      "reading_id": 1,
      "image_filename": "RB02380X.JPG",
      "suggested_area": "Master Bedroom",
      "confidence": "HIGH",
      "reasoning": "First thermal reading matches first inspection area"
    }}
  ]
}}"""


def infer_thermal_areas(thermal_readings: list, inspection_areas: list) -> dict:
    """
    Use LLM to infer which inspection area each thermal reading belongs to.

    Args:
        thermal_readings: List of thermal reading dicts from thermal_parser.
        inspection_areas: List of impacted_area dicts from inspection_extractor.

    Returns:
        Dict with area_mappings list.
    """
    log_stage_start("2.3 Thermal Area Inference", {
        "thermal_readings_count": len(thermal_readings),
        "inspection_areas_count": len(inspection_areas),
    })

    # Build compact representations for the prompt
    thermal_summary = []
    for r in thermal_readings:
        thermal_summary.append(
            f"  Reading {r['reading_id']}: File={r.get('image_filename', 'N/A')}, "
            f"ΔT={r.get('delta_t', 'N/A')}°C, Severity={r.get('severity', 'N/A')}"
        )

    area_summary = []
    for a in inspection_areas:
        area_name = a.get("area_name", "Unknown")
        neg_issues = a.get("negative_side", {}).get("issues", [])
        area_summary.append(
            f"  Area {a.get('area_id', '?')}: {area_name} "
            f"(Issues: {', '.join(neg_issues[:3]) if neg_issues else 'none listed'})"
        )

    prompt = AREA_INFERENCE_PROMPT.replace(
        "{thermal_readings}", "\n".join(thermal_summary)
    ).replace(
        "{inspection_areas}", "\n".join(area_summary)
    )

    result = call_llm(
        prompt=prompt,
        system_prompt=SYSTEM_PROMPT,
        expect_json=True,
    )

    # Ensure structure
    if isinstance(result, dict):
        result.setdefault("area_mappings", [])
    else:
        result = {"area_mappings": []}

    log_stage_end("2.3 Thermal Area Inference", {
        "mappings_returned": len(result.get("area_mappings", [])),
    })

    return result
