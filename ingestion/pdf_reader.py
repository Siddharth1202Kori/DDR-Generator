"""
ingestion/pdf_reader.py — PyMuPDF text extraction, page-by-page with block positions.

Plan 1.1 requirements:
  - Extract BOTH raw text AND positional blocks (x0, y0, x1, y1, text)
  - Store output as: [{ "page": N, "text": "...", "blocks": [...] }]
  - Skip blank pages (< 20 chars of text)
  - Concatenate all page texts into one full_text for LLM consumption
  - KEEP the per-page structure for image mapping
"""

import fitz  # PyMuPDF

from config.settings import BLANK_PAGE_CHAR_THRESHOLD
from utils.logger import get_logger, log_stage_start, log_stage_end

logger = get_logger(__name__)


def extract_text_from_pdf(pdf_path: str) -> dict:
    """
    Extract text and positional block data from every page of a PDF.

    Returns:
        {
            "pages": [
                {
                    "page": 1,
                    "text": "full page text...",
                    "blocks": [(x0, y0, x1, y1, "text", block_no, block_type), ...],
                    "skipped": False
                },
                ...
            ],
            "full_text": "concatenated text from all non-skipped pages",
            "total_pages": int,
            "skipped_pages": [int, ...]
        }
    """
    log_stage_start("1.1 PDF Text Extraction", {"pdf_path": pdf_path})

    doc = fitz.open(pdf_path)
    pages = []
    skipped_pages = []
    full_text_parts = []

    for page_num in range(len(doc)):
        page = doc[page_num]

        # Extract raw text
        raw_text = page.get_text("text")

        # Extract positional blocks — returns list of tuples:
        # (x0, y0, x1, y1, "text", block_no, block_type)
        # block_type: 0 = text, 1 = image
        blocks = page.get_text("blocks")

        # Filter: text blocks only (block_type == 0)
        text_blocks = [b for b in blocks if b[6] == 0]

        # Detect blank/separator pages
        stripped_text = raw_text.strip()
        is_blank = len(stripped_text) < BLANK_PAGE_CHAR_THRESHOLD

        page_data = {
            "page": page_num + 1,  # 1-indexed
            "text": raw_text,
            "blocks": text_blocks,
            "skipped": is_blank,
        }
        pages.append(page_data)

        if is_blank:
            skipped_pages.append(page_num + 1)
            logger.debug(
                f"Page {page_num + 1}: SKIPPED (only {len(stripped_text)} chars)"
            )
        else:
            full_text_parts.append(f"--- PAGE {page_num + 1} ---\n{raw_text}")
            logger.debug(
                f"Page {page_num + 1}: {len(stripped_text)} chars, "
                f"{len(text_blocks)} text blocks"
            )

    total_pages = len(doc)
    doc.close()

    full_text = "\n\n".join(full_text_parts)

    result = {
        "pages": pages,
        "full_text": full_text,
        "total_pages": total_pages,
        "skipped_pages": skipped_pages,
    }

    log_stage_end("1.1 PDF Text Extraction", {
        "total_pages": result["total_pages"],
        "skipped_pages_count": len(skipped_pages),
        "full_text_length": len(full_text),
    })

    return result
