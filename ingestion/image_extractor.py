"""
ingestion/image_extractor.py — PyMuPDF image extraction from PDF XObjects.

Plan 1.2 requirements:
  - Extract embedded XObject images per page
  - Save to tmp/inspection_images/ or tmp/thermal_images/
  - Filter out non-photo images (< 100x100 pixels)
  - Store an image index with page, path, width, height
  - Also extract image bounding boxes on the page for caption mapping

For THERMAL PDFs:
  - Uses get_image_rects() to identify only images ACTUALLY RENDERED on each page
  - Filters by rendered bounding box size (> 200px) to isolate the two main photos
  - Avoids extracting shared template icons/logos that appear on every page
"""

import fitz  # PyMuPDF
from pathlib import Path
from PIL import Image
import io

from config.settings import MIN_IMAGE_SIZE
from utils.logger import get_logger, log_stage_start, log_stage_end

logger = get_logger(__name__)


def extract_images_from_pdf(pdf_path: str, output_dir: str) -> dict:
    """
    Extract all embedded images from a PDF, saving to output_dir.

    Args:
        pdf_path: Path to the PDF file.
        output_dir: Directory to save extracted images.

    Returns:
        {
            "image_index": [
                {
                    "page": 1,
                    "img_index": 0,
                    "path": "tmp/.../page1_img0.png",
                    "width": 640,
                    "height": 480,
                    "xref": 42,
                    "filtered": False
                },
                ...
            ],
            "page_image_map": {
                1: ["tmp/.../page1_img0.png", ...],
                ...
            },
            "filtered_count": int,
            "total_extracted": int
        }
    """
    log_stage_start("1.2 Image Extraction", {
        "pdf_path": pdf_path,
        "output_dir": output_dir,
    })

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    doc = fitz.open(pdf_path)
    image_index = []
    page_image_map = {}
    filtered_count = 0
    total_extracted = 0

    for page_num in range(len(doc)):
        page = doc[page_num]
        image_list = page.get_images(full=True)
        page_key = page_num + 1  # 1-indexed
        page_image_map[page_key] = []

        for img_idx, img_info in enumerate(image_list):
            xref = img_info[0]

            try:
                base_image = doc.extract_image(xref)
            except Exception as e:
                logger.warning(
                    f"Page {page_key}, img {img_idx}: Failed to extract xref={xref} — {e}"
                )
                continue

            img_bytes = base_image["image"]
            img_ext = base_image["ext"]
            width = base_image.get("width", 0)
            height = base_image.get("height", 0)

            # ── Filter: skip images smaller than MIN_IMAGE_SIZE x MIN_IMAGE_SIZE ──
            if width < MIN_IMAGE_SIZE or height < MIN_IMAGE_SIZE:
                filtered_count += 1
                logger.debug(
                    f"Page {page_key}, img {img_idx}: FILTERED "
                    f"({width}x{height} < {MIN_IMAGE_SIZE}px threshold)"
                )
                image_index.append({
                    "page": page_key,
                    "img_index": img_idx,
                    "path": None,
                    "width": width,
                    "height": height,
                    "xref": xref,
                    "filtered": True,
                })
                continue

            # ── Save image ──
            # Convert to PNG for consistency
            img_filename = f"page{page_key}_img{img_idx}.png"
            img_path = output_path / img_filename

            try:
                # Use Pillow to normalize format to PNG
                pil_img = Image.open(io.BytesIO(img_bytes))
                pil_img.save(str(img_path), format="PNG")
            except Exception as e:
                # Fallback: save raw bytes with original extension
                logger.warning(
                    f"Page {page_key}, img {img_idx}: Pillow conversion failed, "
                    f"saving raw .{img_ext} — {e}"
                )
                img_filename = f"page{page_key}_img{img_idx}.{img_ext}"
                img_path = output_path / img_filename
                with open(img_path, "wb") as f:
                    f.write(img_bytes)

            total_extracted += 1
            img_path_str = str(img_path)
            page_image_map[page_key].append(img_path_str)

            image_index.append({
                "page": page_key,
                "img_index": img_idx,
                "path": img_path_str,
                "width": width,
                "height": height,
                "xref": xref,
                "filtered": False,
            })

            logger.debug(
                f"Page {page_key}, img {img_idx}: Saved {img_filename} "
                f"({width}x{height})"
            )

    doc.close()

    result = {
        "image_index": image_index,
        "page_image_map": page_image_map,
        "filtered_count": filtered_count,
        "total_extracted": total_extracted,
    }

    log_stage_end("1.2 Image Extraction", {
        "total_extracted": total_extracted,
        "filtered_out": filtered_count,
        "pages_with_images": len([p for p in page_image_map.values() if p]),
    })

    return result


def extract_thermal_images_from_pdf(pdf_path: str, output_dir: str) -> dict:
    """
    Extract ONLY the two main photo images per page from a FLIR thermal PDF.
    
    FLIR thermal PDFs embed ALL images as global xrefs that appear on every page.
    We use get_image_rects() to find which images are ACTUALLY RENDERED on each
    page, then filter by bounding box size to isolate the two main photos
    (IR thermal + Visual reference).
    
    On each page:
      - Top image (y position ~80) = IR Thermal Image
      - Bottom image (y position ~330) = Visual Reference Photo
    
    Args:
        pdf_path: Path to the thermal PDF file.
        output_dir: Directory to save extracted images.
    
    Returns:
        {
            "page_image_map": {
                1: ["/path/to/ir.png", "/path/to/visual.png"],
                ...
            },
            "total_extracted": int
        }
    """
    log_stage_start("1.2 Thermal Image Extraction", {
        "pdf_path": pdf_path,
        "output_dir": output_dir,
    })

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    doc = fitz.open(pdf_path)
    page_image_map = {}
    total_extracted = 0

    for page_num in range(len(doc)):
        page = doc[page_num]
        page_key = page_num + 1
        page_image_map[page_key] = []

        image_list = page.get_images(full=True)
        rendered_photos = []

        for img_info in image_list:
            xref = img_info[0]
            rects = page.get_image_rects(xref)

            if not rects:
                continue

            # Check if this image is rendered large enough to be a real photo
            for rect in rects:
                rect_w = rect.x1 - rect.x0
                rect_h = rect.y1 - rect.y0

                if rect_w > 200 and rect_h > 200:
                    rendered_photos.append({
                        "xref": xref,
                        "y_pos": rect.y0,
                        "rect": rect,
                    })

        # Sort by Y position (top to bottom): IR image is on top, visual is below
        rendered_photos.sort(key=lambda x: x["y_pos"])

        for idx, photo in enumerate(rendered_photos):
            xref = photo["xref"]
            try:
                base_image = doc.extract_image(xref)
                img_bytes = base_image["image"]

                label = "ir" if idx == 0 else "visual"
                img_filename = f"page{page_key}_{label}.png"
                img_path = output_path / img_filename

                pil_img = Image.open(io.BytesIO(img_bytes))
                pil_img.save(str(img_path), format="PNG")

                img_path_str = str(img_path)
                page_image_map[page_key].append(img_path_str)
                total_extracted += 1

                logger.debug(
                    f"Page {page_key}: Extracted {label} image "
                    f"(xref={xref}, y={photo['y_pos']:.0f})"
                )
            except Exception as e:
                logger.warning(f"Page {page_key}: Failed to extract xref={xref} — {e}")

    total_pages = len(doc)
    doc.close()

    log_stage_end("1.2 Thermal Image Extraction", {
        "total_pages": total_pages,
        "total_extracted": total_extracted,
    })

    return {
        "page_image_map": page_image_map,
        "total_extracted": total_extracted,
    }


def get_image_positions_on_page(pdf_path: str, page_num: int) -> list:
    """
    Get bounding box positions of all images on a specific page.

    Used by caption_mapper to associate nearby text with images.

    Args:
        pdf_path: Path to the PDF.
        page_num: 0-indexed page number.

    Returns:
        List of dicts: [{ "id": "page1_img0", "x0": f, "y0": f, "x1": f, "y1": f, "xref": int }, ...]
    """
    doc = fitz.open(pdf_path)
    page = doc[page_num]
    positions = []

    image_list = page.get_images(full=True)

    for img_idx, img_info in enumerate(image_list):
        xref = img_info[0]

        # Get all rectangles where this image appears on the page
        rects = page.get_image_rects(xref)
        for rect in rects:
            positions.append({
                "id": f"page{page_num + 1}_img{img_idx}",
                "x0": rect.x0,
                "y0": rect.y0,
                "x1": rect.x1,
                "y1": rect.y1,
                "xref": xref,
            })

    doc.close()
    return positions
