"""
config/settings.py — All env vars, API keys, model names, paths.

Loads from .env on import. Validates all required keys exist before
the pipeline proceeds. If validation fails → exit immediately.
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# ──────────────────────────────────────────────────────────────
# Load .env from project root
# ──────────────────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

# ──────────────────────────────────────────────────────────────
# API Keys (Mistral)
# ──────────────────────────────────────────────────────────────
MISTRAL_API_KEY = os.getenv("MISTRAL_API_KEY", "")

# ──────────────────────────────────────────────────────────────
# Input File Paths
# ──────────────────────────────────────────────────────────────
INSPECTION_PDF_PATH = os.getenv("INSPECTION_PDF_PATH", "./inputs/Sample_Report.pdf")
THERMAL_PDF_PATH = os.getenv("THERMAL_PDF_PATH", "./inputs/Thermal_Images.pdf")

# ──────────────────────────────────────────────────────────────
# Output & Temp Directories
# ──────────────────────────────────────────────────────────────
OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", "./outputs"))
TMP_DIR = PROJECT_ROOT / "tmp"
INSPECTION_IMAGES_DIR = TMP_DIR / "inspection_images"
THERMAL_IMAGES_DIR = TMP_DIR / "thermal_images"

# ──────────────────────────────────────────────────────────────
# LLM Settings (Mistral)
# ──────────────────────────────────────────────────────────────
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

LLM_MODEL = os.getenv("LLM_MODEL", "llama3-70b-8192")
LLM_MAX_RETRIES = int(os.getenv("LLM_MAX_RETRIES", "5"))
LLM_RETRY_BACKOFF_BASE = int(os.getenv("LLM_RETRY_BACKOFF_BASE", "4"))

# ──────────────────────────────────────────────────────────────
# Processing Thresholds
# ──────────────────────────────────────────────────────────────
MIN_IMAGE_SIZE = int(os.getenv("MIN_IMAGE_SIZE", "100"))
BLANK_PAGE_CHAR_THRESHOLD = int(os.getenv("BLANK_PAGE_CHAR_THRESHOLD", "20"))


def validate_settings():
    """
    Validate all required config before the pipeline starts.
    Returns list of error strings. Empty list = all good.
    """
    errors = []

    # API key
    if not GROQ_API_KEY or GROQ_API_KEY == "your-groq-api-key-here":
        errors.append(
            "GROQ_API_KEY is missing or still set to placeholder. "
            "Set it in .env file."
        )

    # Input files
    inspection_path = Path(INSPECTION_PDF_PATH)
    if not inspection_path.exists():
        errors.append(
            f"Inspection PDF not found at: {inspection_path.resolve()}"
        )

    thermal_path = Path(THERMAL_PDF_PATH)
    if not thermal_path.exists():
        errors.append(
            f"Thermal PDF not found at: {thermal_path.resolve()}"
        )

    # Output directory
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    return errors


def validate_or_exit():
    """Run validation. If any errors, print them and exit immediately."""
    errors = validate_settings()
    if errors:
        print("\n" + "=" * 60)
        print("❌ CONFIGURATION VALIDATION FAILED")
        print("=" * 60)
        for i, err in enumerate(errors, 1):
            print(f"  {i}. {err}")
        print("=" * 60)
        print("Fix the above issues and re-run.\n")
        sys.exit(1)
