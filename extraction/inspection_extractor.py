"""
extraction/inspection_extractor.py — Calls LLM with inspection text,
returns structured dict.

Sends the full inspection text to Mistral with the inspection_extraction prompt.
Validates output against the JSON schema from constants.
Handles chunked extraction for long reports.
"""

import jsonschema

from extraction.llm_client import call_llm, call_llm_chunked, split_text_by_sections
from config.constants import INSPECTION_JSON_SCHEMA
from utils.logger import get_logger, log_stage_start, log_stage_end

logger = get_logger(__name__)

SYSTEM_PROMPT = """You are an expert building inspector analyst.
You extract structured data from inspection reports into JSON.

CRITICAL RULES:
- Return ONLY valid JSON — no markdown fences, no explanations
- Never invent facts not present in the text
- If a field is missing from the text, use null
- Normalize area abbreviations: M.B → Master Bedroom, W.C → Washroom/WC, B.R → Bedroom
- Combine duplicate observations about the same area
- Extract ALL photo number references mentioned in the text"""

EXTRACTION_PROMPT = """Extract ALL observations from this inspection report into the following JSON structure:

{{
  "property_info": {{
    "client_details": {{
      "name": null,
      "address": null,
      "email": null,
      "contact": null,
      "cse_number": null,
      "date_of_enquiry": null,
      "date_of_inspection": null,
      "time_of_inspection": null,
      "inspected_by": null
    }},
    "site_description": {{
      "site_address": null,
      "year_of_construction": null,
      "age_of_building": null,
      "previous_repairs": null
    }}
  }},
  "overall_score": null,
  "flagged_items_count": null,
  "impacted_areas": [
    {{
      "area_id": 1,
      "area_name": "Area Name",
      "negative_side": {{
        "description": "observations from negative/affected side",
        "photo_numbers": [1, 2],
        "issues": ["issue 1", "issue 2"]
      }},
      "positive_side": {{
        "description": "observations from positive/source side",
        "photo_numbers": [3],
        "issues": ["issue 1"]
      }}
    }}
  ],
  "checklist_findings": {{
    "wc": {{}},
    "external_wall": {{}}
  }},
  "summary_table": [
    {{
      "point_no": "1",
      "impacted_area": "area name",
      "exposed_area": "source area"
    }}
  ]
}}

INSPECTION REPORT TEXT:
{text}"""


def extract_inspection_data(full_text: str) -> dict:
    """
    Extract structured inspection data from the full inspection report text.

    Args:
        full_text: Concatenated text from the inspection PDF.

    Returns:
        Structured dict matching the inspection JSON schema.
    """
    log_stage_start("2.2 Inspection Extraction", {
        "text_length": len(full_text),
    })

    # Check if text needs chunking
    chunks = split_text_by_sections(full_text, max_tokens=12000)

    if len(chunks) == 1:
        # Single call
        prompt = EXTRACTION_PROMPT.replace("{text}", full_text)
        result = call_llm(
            prompt=prompt,
            system_prompt=SYSTEM_PROMPT,
            expect_json=True,
        )
    else:
        # Chunked extraction — merge impacted_areas arrays
        result = call_llm_chunked(
            text_chunks=chunks,
            prompt_template=EXTRACTION_PROMPT,
            system_prompt=SYSTEM_PROMPT,
            expect_json=True,
            merge_key="impacted_areas",
        )

    # ── Schema Validation ──
    try:
        jsonschema.validate(instance=result, schema=INSPECTION_JSON_SCHEMA)
        logger.info("Schema validation: PASSED")
    except jsonschema.ValidationError as e:
        logger.warning(
            f"Schema validation WARNING: {e.message} "
            f"(path: {list(e.absolute_path)})"
        )
        # Don't crash — log and continue. The LLM output may still be usable.

    # ── Post-processing ──
    if isinstance(result, dict):
        # Ensure required keys exist
        result.setdefault("property_info", {})
        result.setdefault("impacted_areas", [])
        result.setdefault("checklist_findings", {})
        result.setdefault("summary_table", [])
        result.setdefault("overall_score", None)
        result.setdefault("flagged_items_count", None)

        # Count areas and issues for logging
        area_count = len(result.get("impacted_areas", []))
        total_issues = sum(
            len(a.get("negative_side", {}).get("issues", []))
            + len(a.get("positive_side", {}).get("issues", []))
            for a in result.get("impacted_areas", [])
        )

        log_stage_end("2.2 Inspection Extraction", {
            "areas_extracted": area_count,
            "total_issues": total_issues,
            "has_property_info": bool(result.get("property_info")),
            "has_summary_table": bool(result.get("summary_table")),
        })
    else:
        logger.warning("Inspection extraction returned non-dict result")
        log_stage_end("2.2 Inspection Extraction", {"result_type": type(result).__name__})

    return result
