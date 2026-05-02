"""
ingestion — Stage 1: PDF ingestion pipeline.

Extracts text, images, captions, and thermal data from input PDFs.
"""

from ingestion.pdf_reader import extract_text_from_pdf
from ingestion.image_extractor import extract_images_from_pdf
from ingestion.caption_mapper import map_captions_to_images
from ingestion.thermal_parser import parse_all_thermal_pages

__all__ = [
    "extract_text_from_pdf",
    "extract_images_from_pdf",
    "map_captions_to_images",
    "parse_all_thermal_pages",
]
