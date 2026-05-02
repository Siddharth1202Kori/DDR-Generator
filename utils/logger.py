"""
utils/logger.py — Structured logging setup used across all modules.

Logs to BOTH console (colorized) and a timestamped file in outputs/.
Every stage logs: start time, input received, output produced, errors.
"""

import logging
import sys
from datetime import datetime
from pathlib import Path


_logger_initialized = False
_run_timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")


def get_logger(name: str = "ddr-generator") -> logging.Logger:
    """
    Get or create the project-wide logger.

    First call initializes handlers (console + file).
    Subsequent calls return the same logger instance.
    """
    global _logger_initialized

    logger = logging.getLogger(name)

    if not _logger_initialized:
        logger.setLevel(logging.DEBUG)

        # ── Console Handler (INFO+) ─────────────────────────
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(logging.INFO)
        console_fmt = logging.Formatter(
            "%(asctime)s │ %(levelname)-8s │ %(name)s │ %(message)s",
            datefmt="%H:%M:%S",
        )
        console_handler.setFormatter(console_fmt)
        logger.addHandler(console_handler)

        # ── File Handler (DEBUG+) ───────────────────────────
        # Create outputs/ if it doesn't exist
        outputs_dir = Path(__file__).resolve().parent.parent / "outputs"
        outputs_dir.mkdir(parents=True, exist_ok=True)

        log_file = outputs_dir / f"run_{_run_timestamp}.log"
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_fmt = logging.Formatter(
            "%(asctime)s │ %(levelname)-8s │ %(name)s │ %(funcName)s:%(lineno)d │ %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        file_handler.setFormatter(file_fmt)
        logger.addHandler(file_handler)

        _logger_initialized = True
        logger.info(f"Logger initialized. Log file: {log_file}")

    return logger


def log_stage_start(stage_name: str, inputs: dict = None):
    """Log the start of a pipeline stage with its inputs."""
    logger = get_logger()
    logger.info("=" * 60)
    logger.info(f"▶ STAGE START: {stage_name}")
    if inputs:
        for key, val in inputs.items():
            # Truncate long values for readability
            val_str = str(val)
            if len(val_str) > 200:
                val_str = val_str[:200] + "..."
            logger.info(f"  Input: {key} = {val_str}")
    logger.info("=" * 60)


def log_stage_end(stage_name: str, outputs: dict = None):
    """Log the end of a pipeline stage with its outputs."""
    logger = get_logger()
    logger.info("-" * 60)
    logger.info(f"✔ STAGE COMPLETE: {stage_name}")
    if outputs:
        for key, val in outputs.items():
            val_str = str(val)
            if len(val_str) > 200:
                val_str = val_str[:200] + "..."
            logger.info(f"  Output: {key} = {val_str}")
    logger.info("-" * 60)


def log_stage_error(stage_name: str, error: Exception):
    """Log a stage failure with full traceback."""
    logger = get_logger()
    logger.error("!" * 60)
    logger.error(f"✘ STAGE FAILED: {stage_name}")
    logger.exception(error)
    logger.error("!" * 60)
