"""
report/image_mapper.py — Builds final image map for placeholder replacement.

Maps:
  PHOTO_N     → inspection image path (from caption_map)
  THERMAL_N_IR    → thermal IR image path
  THERMAL_N_VISUAL → thermal visual image path
"""

import re
from pathlib import Path
from utils.logger import get_logger

logger = get_logger(__name__)


def build_image_map(caption_data: dict, thermal_readings: list) -> dict:
    """
    Build lookup dict: placeholder_key → file_path.

    Args:
        caption_data: Dict with caption_map from caption_mapper.
        thermal_readings: List of thermal reading dicts.

    Returns:
        {
            "PHOTO_1": "/path/to/page3_img0.png",
            "THERMAL_1_IR": "/path/to/page1_img0.png",
            "THERMAL_1_VISUAL": "/path/to/page1_img1.png",
            ...
        }
    """
    image_map = {}

    # ── Inspection photos ──
    caption_map = caption_data.get("caption_map", {})
    for label, info in caption_map.items():
        # Extract number from "Photo 42" or "Image 3"
        match = re.search(r'(\d+)', label)
        if match:
            num = match.group(1)
            key = f"PHOTO_{num}"
            path = info.get("path")
            if path and Path(path).exists():
                image_map[key] = path
            else:
                image_map[key] = None  # placeholder for "Image Not Available"
                logger.debug(f"{key}: path={path}, exists={Path(path).exists() if path else False}")

    # ── Unlabeled images (supplementary) ──
    for img in caption_data.get("unlabeled_images", []):
        label = img.get("label", "")
        path = img.get("path")
        if path and Path(path).exists():
            image_map[label] = path

    # ── Thermal images ──
    for reading in thermal_readings:
        rid = reading.get("reading_id", 0)

        ir_path = reading.get("thermal_image_path")
        if ir_path and Path(ir_path).exists():
            image_map[f"THERMAL_{rid}_IR"] = ir_path
        else:
            image_map[f"THERMAL_{rid}_IR"] = None

        vis_path = reading.get("visual_image_path")
        if vis_path and Path(vis_path).exists():
            image_map[f"THERMAL_{rid}_VISUAL"] = vis_path
        else:
            image_map[f"THERMAL_{rid}_VISUAL"] = None

    total = len(image_map)
    available = len([v for v in image_map.values() if v is not None])
    logger.info(f"Image map built: {available}/{total} images available ({available/total*100:.0f}%)" if total else "Image map: empty")

    return image_map
