"""
ingestion/caption_mapper.py — Maps photo numbers to captions using block position analysis.

Plan 1.3 requirements:
  Two-pass strategy:
    Pass 1 — Label Detection: scan text blocks for "Photo \\d+" or "Image \\d+" patterns
    Pass 2 — Proximity Matching: match labels to nearest image within 80px vertically

  Output: { "Photo 1": { "path": "tmp/...", "status": "OK" }, ... }
  
  Edge cases:
    - Label exists but no image nearby → status: NOT_FOUND, path: null
    - Image exists but no label → label: UNLABELED_<page>_<index>
"""

import re
from pathlib import Path

from ingestion.image_extractor import get_image_positions_on_page
from utils.logger import get_logger, log_stage_start, log_stage_end

logger = get_logger(__name__)

# Vertical proximity threshold in PDF points (1 point ≈ 1/72 inch)
CAPTION_PROXIMITY_PX = 80


def map_captions_to_images(
    pdf_path: str,
    page_data: list,
    image_index: list,
) -> dict:
    """
    Map photo/image labels in text to extracted image files.

    Args:
        pdf_path: Path to the PDF (needed for bounding box queries).
        page_data: List of page dicts from pdf_reader (with "blocks" and "page").
        image_index: List of image dicts from image_extractor.

    Returns:
        {
            "caption_map": {
                "Photo 1": { "path": "tmp/...", "page": 3, "status": "OK" },
                "Photo 2": { "path": null, "page": 5, "status": "NOT_FOUND" },
                ...
            },
            "unlabeled_images": [
                { "id": "page3_img2", "path": "tmp/...", "label": "UNLABELED_3_2" },
                ...
            ]
        }
    """
    log_stage_start("1.3 Caption Mapping", {"pdf_path": pdf_path})

    caption_map = {}
    labeled_image_ids = set()  # Track which images got labels

    # ── Pass 1: Label Detection ──────────────────────────────
    # Find all text blocks matching "Photo N" or "Image N"
    label_pattern = re.compile(r'(Photo|Image)\s+(\d+)', re.IGNORECASE)

    label_positions = []  # [{ "label": "Photo 1", "page": 3, "x": f, "y": f }]

    for page_info in page_data:
        if page_info.get("skipped", False):
            continue

        page_num = page_info["page"]
        blocks = page_info.get("blocks", [])

        for block in blocks:
            # blocks are tuples: (x0, y0, x1, y1, text, block_no, block_type)
            text = block[4] if len(block) > 4 else ""
            matches = label_pattern.findall(text)
            for match in matches:
                label = f"{match[0]} {match[1]}"
                label_positions.append({
                    "label": label,
                    "number": int(match[1]),
                    "page": page_num,
                    "x": block[0],  # x0
                    "y": block[1],  # y0 (top of text block)
                    "y_bottom": block[3],  # y1 (bottom of text block)
                })

    logger.info(f"Pass 1: Found {len(label_positions)} photo/image labels")

    # ── Pass 2: Proximity Matching ───────────────────────────
    # For each label, find the nearest image on the same page

    for label_info in label_positions:
        page_num = label_info["page"]
        label_y = label_info["y"]
        label_y_bottom = label_info["y_bottom"]
        label = label_info["label"]

        # Get image bounding boxes on this page (0-indexed for fitz)
        try:
            img_positions = get_image_positions_on_page(pdf_path, page_num - 1)
        except Exception as e:
            logger.warning(f"Failed to get image positions for page {page_num}: {e}")
            caption_map[label] = {
                "path": None,
                "page": page_num,
                "status": "NOT_FOUND",
            }
            continue

        # Find images whose bottom edge (y1) is ABOVE the label text (y0),
        # or whose top edge (y0) is near the label.
        # Strategy: find the nearest image — either above or below the label.
        best_match = None
        best_distance = float("inf")

        for img_pos in img_positions:
            # Distance: how far is the image's bottom from the label's top?
            dist_above = abs(img_pos["y1"] - label_y)
            # Distance: how far is the image's top from the label's bottom?
            dist_below = abs(img_pos["y0"] - label_y_bottom)
            min_dist = min(dist_above, dist_below)

            if min_dist < best_distance and min_dist <= CAPTION_PROXIMITY_PX:
                best_distance = min_dist
                best_match = img_pos

        if best_match:
            # Look up the file path from image_index
            img_id = best_match["id"]
            matching_entry = next(
                (
                    img for img in image_index
                    if f"page{img['page']}_img{img['img_index']}" == img_id
                    and not img.get("filtered", False)
                ),
                None,
            )

            if matching_entry and matching_entry.get("path"):
                caption_map[label] = {
                    "path": matching_entry["path"],
                    "page": page_num,
                    "status": "OK",
                }
                labeled_image_ids.add(img_id)
                logger.debug(
                    f"Matched: {label} → {matching_entry['path']} "
                    f"(distance: {best_distance:.1f}px)"
                )
            else:
                caption_map[label] = {
                    "path": None,
                    "page": page_num,
                    "status": "NOT_FOUND",
                }
                logger.warning(f"{label}: Image found in proximity but file was filtered or missing")
        else:
            caption_map[label] = {
                "path": None,
                "page": page_num,
                "status": "NOT_FOUND",
            }
            logger.warning(
                f"{label} (page {page_num}): No image found within "
                f"{CAPTION_PROXIMITY_PX}px proximity"
            )

    # ── Collect unlabeled images ─────────────────────────────
    unlabeled_images = []
    for img_entry in image_index:
        if img_entry.get("filtered", False):
            continue
        img_id = f"page{img_entry['page']}_img{img_entry['img_index']}"
        if img_id not in labeled_image_ids:
            unlabeled_images.append({
                "id": img_id,
                "path": img_entry.get("path"),
                "label": f"UNLABELED_{img_entry['page']}_{img_entry['img_index']}",
            })

    if unlabeled_images:
        logger.info(
            f"Pass 2: {len(unlabeled_images)} images have no label "
            f"(marked as UNLABELED)"
        )

    not_found = [k for k, v in caption_map.items() if v["status"] == "NOT_FOUND"]
    if not_found:
        logger.warning(
            f"Pass 2: {len(not_found)} labels have no matching image: {not_found}"
        )

    result = {
        "caption_map": caption_map,
        "unlabeled_images": unlabeled_images,
    }

    log_stage_end("1.3 Caption Mapping", {
        "labels_found": len(caption_map),
        "labels_matched": len([v for v in caption_map.values() if v["status"] == "OK"]),
        "labels_not_found": len(not_found),
        "unlabeled_images": len(unlabeled_images),
    })

    return result