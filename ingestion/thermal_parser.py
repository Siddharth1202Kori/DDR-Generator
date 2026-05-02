"""
ingestion/thermal_parser.py — Per-page thermal data parser.

Plan 1.4 requirements:
  - Extract hotspot, coldspot, emissivity, reflected_temp, image_filename, date via regex
  - Calculate delta_t = hotspot - coldspot IN CODE (not LLM)
  - Apply severity thresholds from config/constants.py
  - Map images: index 0 = IR thermal, index 1 = visual photo (heuristic, logged)
  - If regex fails → parse_status: FAILED with raw text preserved
  - Output a list of structured reading dicts
"""

import re

from config.constants import THERMAL_REGEX_PATTERNS, classify_thermal_severity
from utils.logger import get_logger, log_stage_start, log_stage_end

logger = get_logger(__name__)


def parse_thermal_page(page_text: str, page_images: list, reading_id: int) -> dict:
    """
    Parse one thermal report page into a structured reading.

    Args:
        page_text: Raw text from one page of the thermal PDF.
        page_images: List of image file paths extracted from this page.
        reading_id: Sequential ID for this reading.

    Returns:
        A structured dict matching the plan's output schema.
    """
    result = {
        "reading_id": reading_id,
        "image_filename": None,
        "date": None,
        "hotspot_celsius": None,
        "coldspot_celsius": None,
        "delta_t": None,
        "emissivity": None,
        "reflected_temp": None,
        "severity": None,
        "interpretation": None,
        "thermal_image_path": None,
        "visual_image_path": None,
        "parse_status": "OK",
        "raw_text": None,  # Only populated on FAILED
    }

    # ── Extract fields using regex patterns from constants ──
    patterns = THERMAL_REGEX_PATTERNS

    # Image filename
    match = re.search(patterns["image_filename"], page_text, re.IGNORECASE)
    if match:
        result["image_filename"] = match.group(1)

    # Hotspot temperature
    match = re.search(patterns["hotspot"], page_text)
    if match:
        result["hotspot_celsius"] = float(match.group(1))

    # Coldspot temperature
    match = re.search(patterns["coldspot"], page_text)
    if match:
        result["coldspot_celsius"] = float(match.group(1))

    # Emissivity
    match = re.search(patterns["emissivity"], page_text)
    if match:
        result["emissivity"] = float(match.group(1))

    # Reflected temperature
    match = re.search(patterns["reflected_temp"], page_text, re.IGNORECASE)
    if match:
        result["reflected_temp"] = float(match.group(1))

    # Date
    match = re.search(patterns["date"], page_text)
    if match:
        result["date"] = match.group(1)

    # ── Calculate delta_t ────────────────────────────────────
    if result["hotspot_celsius"] is not None and result["coldspot_celsius"] is not None:
        result["delta_t"] = round(
            result["hotspot_celsius"] - result["coldspot_celsius"], 2
        )

        # Apply severity classification
        severity_info = classify_thermal_severity(result["delta_t"])
        result["severity"] = severity_info["severity"]
        result["interpretation"] = severity_info["interpretation"]
    else:
        # Failed to extract critical temperature data
        result["parse_status"] = "FAILED"
        result["raw_text"] = page_text.strip()
        severity_info = classify_thermal_severity(None)
        result["severity"] = severity_info["severity"]
        result["interpretation"] = severity_info["interpretation"]
        logger.warning(
            f"Reading {reading_id}: FAILED to extract hotspot/coldspot. "
            f"Raw text preserved for manual review."
        )

    # ── Map thermal images ──
    # The new extract_thermal_images_from_pdf() provides images in order: [ir, visual]
    # identified by bounding box position on the page (top = IR, bottom = Visual)
    if len(page_images) >= 2:
        result["thermal_image_path"] = page_images[0]
        result["visual_image_path"] = page_images[1]
        logger.debug(
            f"Reading {reading_id}: IR={page_images[0]}, Visual={page_images[1]}"
        )
    elif len(page_images) == 1:
        result["thermal_image_path"] = page_images[0]
        logger.warning(f"Reading {reading_id}: Only 1 image found on this page.")
    else:
        logger.warning(f"Reading {reading_id}: No images found on this page.")

    return result


def parse_all_thermal_pages(page_data: list, page_image_map: dict) -> dict:
    """
    Parse all pages from the thermal PDF.

    Args:
        page_data: List of page dicts from pdf_reader.
        page_image_map: Dict {page_num: [image_paths]} from image_extractor.

    Returns:
        {
            "thermal_readings": [reading_dict, ...],
            "total_readings": int,
            "failed_readings": int,
            "severity_summary": { "HIGH": N, "MODERATE": N, "LOW": N, "UNKNOWN": N }
        }
    """
    log_stage_start("1.4 Thermal Parsing", {
        "total_pages": len(page_data),
    })

    readings = []
    reading_id = 1
    severity_counts = {"HIGH": 0, "MODERATE": 0, "LOW": 0, "UNKNOWN": 0}

    for page_info in page_data:
        if page_info.get("skipped", False):
            continue

        page_num = page_info["page"]
        page_text = page_info["text"]

        # Check if this page actually contains thermal data
        # (some pages might be cover/summary pages)
        has_thermal_markers = any(
            re.search(pattern, page_text, re.IGNORECASE)
            for key, pattern in THERMAL_REGEX_PATTERNS.items()
            if key in ("hotspot", "coldspot", "image_filename")
        )

        if not has_thermal_markers:
            logger.debug(
                f"Page {page_num}: No thermal data markers found, skipping."
            )
            continue

        # Get images for this page
        page_images = page_image_map.get(page_num, [])

        reading = parse_thermal_page(page_text, page_images, reading_id)
        readings.append(reading)

        severity_counts[reading["severity"]] += 1
        reading_id += 1

        logger.info(
            f"Reading {reading['reading_id']}: "
            f"File={reading['image_filename']} | "
            f"ΔT={reading['delta_t']}°C | "
            f"Severity={reading['severity']} | "
            f"Status={reading['parse_status']}"
        )

    failed_count = sum(1 for r in readings if r["parse_status"] == "FAILED")

    result = {
        "thermal_readings": readings,
        "total_readings": len(readings),
        "failed_readings": failed_count,
        "severity_summary": severity_counts,
    }

    log_stage_end("1.4 Thermal Parsing", {
        "total_readings": len(readings),
        "failed_readings": failed_count,
        "severity_summary": severity_counts,
    })

    return result