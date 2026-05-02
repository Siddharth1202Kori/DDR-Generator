"""
utils/image_utils.py — Resize images, check quality, convert formats for PDF embedding.
"""

from pathlib import Path
from PIL import Image

from utils.logger import get_logger

logger = get_logger(__name__)

# Max dimensions for images embedded in the final DDR report
MAX_REPORT_WIDTH = 400  # pixels
MAX_REPORT_HEIGHT = 400  # pixels


def resize_image_for_report(image_path: str, max_width: int = MAX_REPORT_WIDTH, max_height: int = MAX_REPORT_HEIGHT) -> str:
    """
    Resize an image to fit within max dimensions while maintaining aspect ratio.
    Saves the resized version alongside the original with '_resized' suffix.

    Returns the path to the resized image.
    """
    path = Path(image_path)
    if not path.exists():
        logger.warning(f"Image not found for resizing: {image_path}")
        return image_path

    try:
        img = Image.open(path)
        original_size = img.size

        # Only resize if larger than max
        if img.width > max_width or img.height > max_height:
            img.thumbnail((max_width, max_height), Image.Resampling.LANCZOS)
            resized_path = path.parent / f"{path.stem}_resized{path.suffix}"
            img.save(str(resized_path), format="PNG", optimize=True)
            logger.debug(
                f"Resized {path.name}: {original_size} → {img.size}"
            )
            return str(resized_path)
        else:
            return image_path

    except Exception as e:
        logger.warning(f"Failed to resize {image_path}: {e}")
        return image_path


def check_image_quality(image_path: str) -> dict:
    """
    Basic quality check on an extracted image.

    Returns:
        { "valid": bool, "width": int, "height": int, "format": str, "issue": str|None }
    """
    path = Path(image_path)
    if not path.exists():
        return {"valid": False, "width": 0, "height": 0, "format": None, "issue": "File not found"}

    try:
        img = Image.open(path)
        return {
            "valid": True,
            "width": img.width,
            "height": img.height,
            "format": img.format,
            "issue": None,
        }
    except Exception as e:
        return {"valid": False, "width": 0, "height": 0, "format": None, "issue": str(e)}
