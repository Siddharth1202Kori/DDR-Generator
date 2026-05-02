"""
utils/file_utils.py — Temp directory management, JSON save/load, path helpers.

Key behaviors from plan:
  - Auto-create tmp/inspection_images/ and tmp/thermal_images/ at runtime
  - Clear these directories at the START of each new run to avoid stale images
  - If the pipeline crashes, temp dirs are kept for debugging
    (cleared on NEXT run, not on crash)
"""

import json
import shutil
from pathlib import Path
from datetime import datetime

from utils.logger import get_logger

logger = get_logger(__name__)


def setup_tmp_directories(tmp_dir: Path, clear: bool = True) -> dict:
    """
    Create (or clear and recreate) the tmp directories at the start of a run.

    Returns a dict of directory paths created.
    """
    inspection_dir = tmp_dir / "inspection_images"
    thermal_dir = tmp_dir / "thermal_images"

    for dir_path in [inspection_dir, thermal_dir]:
        if dir_path.exists() and clear:
            file_count = len(list(dir_path.iterdir()))
            if file_count > 0:
                logger.info(
                    f"Clearing stale temp directory: {dir_path} ({file_count} files)"
                )
                shutil.rmtree(dir_path)
        dir_path.mkdir(parents=True, exist_ok=True)
        logger.debug(f"Temp directory ready: {dir_path}")

    return {
        "inspection_images": str(inspection_dir),
        "thermal_images": str(thermal_dir),
    }


def save_json(data: dict | list, filepath: Path, indent: int = 2) -> Path:
    """Save data as formatted JSON to the given filepath."""
    filepath = Path(filepath)
    filepath.parent.mkdir(parents=True, exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=indent, ensure_ascii=False)
    logger.debug(f"JSON saved: {filepath} ({filepath.stat().st_size} bytes)")
    return filepath


def load_json(filepath: Path) -> dict | list:
    """Load and return JSON from a file."""
    filepath = Path(filepath)
    if not filepath.exists():
        raise FileNotFoundError(f"JSON file not found: {filepath}")
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    logger.debug(f"JSON loaded: {filepath}")
    return data


def ensure_dir(dir_path: Path) -> Path:
    """Create directory if it doesn't exist. Returns the Path."""
    dir_path = Path(dir_path)
    dir_path.mkdir(parents=True, exist_ok=True)
    return dir_path


def generate_output_filename(prefix: str = "DDR", ext: str = "pdf") -> str:
    """Generate a timestamped output filename."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{prefix}_{ts}.{ext}"


def get_project_root() -> Path:
    """Return the absolute path to the project root directory."""
    return Path(__file__).resolve().parent.parent
