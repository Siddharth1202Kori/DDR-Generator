"""
main.py — Entry point for the DDR Generator pipeline.

Usage:
    python main.py                                # Full pipeline (Stages 1-4)
    python main.py --stage1-only                  # Run only ingestion
    python main.py --from-merged tmp/merged_report.json  # Skip to Stage 4
    python main.py --inspection path.pdf --thermal path.pdf  # Override inputs
"""

import sys
import argparse
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import (
    INSPECTION_PDF_PATH, THERMAL_PDF_PATH,
    TMP_DIR, INSPECTION_IMAGES_DIR, THERMAL_IMAGES_DIR, OUTPUT_DIR,
    validate_or_exit,
)
from utils.logger import get_logger, log_stage_start, log_stage_end, log_stage_error
from utils.file_utils import setup_tmp_directories, save_json, load_json

logger = get_logger("main")


def run_stage_1(inspection_pdf: str, thermal_pdf: str) -> dict:
    """STAGE 1: INGESTION — PDF → text + images + captions + thermal data"""
    log_stage_start("STAGE 1: INGESTION", {"inspection": inspection_pdf, "thermal": thermal_pdf})

    from ingestion.pdf_reader import extract_text_from_pdf
    from ingestion.image_extractor import extract_images_from_pdf, extract_thermal_images_from_pdf
    from ingestion.caption_mapper import map_captions_to_images
    from ingestion.thermal_parser import parse_all_thermal_pages

    # 1.1 Text extraction
    inspection_text = extract_text_from_pdf(inspection_pdf)
    thermal_text = extract_text_from_pdf(thermal_pdf)

    # 1.2 Image extraction
    inspection_images = extract_images_from_pdf(inspection_pdf, str(INSPECTION_IMAGES_DIR))
    # Use the specialized thermal extractor that identifies IR/Visual by bounding box
    thermal_images = extract_thermal_images_from_pdf(thermal_pdf, str(THERMAL_IMAGES_DIR))

    # 1.3 Caption mapping
    caption_data = map_captions_to_images(
        inspection_pdf, inspection_text["pages"], inspection_images["image_index"]
    )

    # 1.4 Thermal parsing
    thermal_readings = parse_all_thermal_pages(
        thermal_text["pages"], thermal_images["page_image_map"]
    )

    output = {
        "inspection_full_text": inspection_text["full_text"],
        "inspection_pages": inspection_text["pages"],
        "inspection_images": inspection_images,
        "thermal_full_text": thermal_text["full_text"],
        "thermal_images": thermal_images,
        "caption_data": caption_data,
        "thermal_readings": thermal_readings,
    }

    log_stage_end("STAGE 1: INGESTION", {
        "inspection_pages": inspection_text["total_pages"],
        "thermal_readings": thermal_readings["total_readings"],
        "images_extracted": inspection_images["total_extracted"] + thermal_images["total_extracted"],
        "captions_matched": len([v for v in caption_data["caption_map"].values() if v["status"] == "OK"]),
    })
    return output


def run_stage_2(stage1: dict) -> dict:
    """STAGE 2: EXTRACTION — text → structured JSON via Mistral LLM"""
    log_stage_start("STAGE 2: EXTRACTION", {})

    from extraction.inspection_extractor import extract_inspection_data
    from extraction.thermal_extractor import infer_thermal_areas

    # 2.2 Inspection extraction
    logger.info("Extracting inspection data via LLM...")
    inspection_data = extract_inspection_data(stage1["inspection_full_text"])
    save_json(inspection_data, TMP_DIR / "inspection_extracted.json")

    # 2.3 Thermal area inference
    logger.info("Inferring thermal area mappings via LLM...")
    thermal_readings_list = stage1["thermal_readings"].get("thermal_readings", [])
    inspection_areas = inspection_data.get("impacted_areas", [])

    llm_area_mappings = []
    if thermal_readings_list and inspection_areas:
        area_inference = infer_thermal_areas(thermal_readings_list, inspection_areas)
        llm_area_mappings = area_inference.get("area_mappings", [])
        save_json(area_inference, TMP_DIR / "thermal_area_inference.json")

    output = {
        "inspection_data": inspection_data,
        "llm_area_mappings": llm_area_mappings,
    }

    log_stage_end("STAGE 2: EXTRACTION", {
        "areas_extracted": len(inspection_areas),
        "area_mappings": len(llm_area_mappings),
    })
    return output


def run_stage_3(stage1: dict, stage2: dict) -> dict:
    """STAGE 3: MERGING — combine + deduplicate + conflict detect"""
    log_stage_start("STAGE 3: MERGING", {})

    from merging.merger import merge_all

    thermal_readings_list = stage1["thermal_readings"].get("thermal_readings", [])

    merged_report = merge_all(
        inspection_data=stage2["inspection_data"],
        thermal_readings=thermal_readings_list,
        llm_area_mappings=stage2["llm_area_mappings"],
        caption_data=stage1["caption_data"],
    )

    log_stage_end("STAGE 3: MERGING", {
        "merged_areas": len(merged_report.get("areas", [])),
        "conflicts": len(merged_report.get("conflicts", [])),
    })
    return merged_report


def run_stage_4(merged_report: dict) -> str:
    """STAGE 4: GENERATION — merged JSON → DDR sections → PDF"""
    log_stage_start("STAGE 4: GENERATION & ASSEMBLY", {})

    from generation.section_generator import generate_all_sections
    from generation.ddr_assembler import assemble_ddr
    from report.image_mapper import build_image_map
    from report.pdf_builder import build_pdf

    # 4.1 Generate all sections
    sections = generate_all_sections(merged_report)
    save_json(sections, TMP_DIR / "generated_sections.json")

    # 4.2 Assemble DDR
    ddr_content = assemble_ddr(sections, merged_report)

    # 4.3 Build image map
    all_thermal = []
    for area in merged_report.get("areas", []):
        all_thermal.extend(area.get("thermal_data", {}).get("thermal_readings", []))

    image_map = build_image_map(
        caption_data={
            "caption_map": merged_report.get("caption_map", {}),
            "unlabeled_images": merged_report.get("unlabeled_images", []),
        },
        thermal_readings=all_thermal,
    )

    # 4.4 Build PDF
    pdf_path = build_pdf(ddr_content, image_map, str(OUTPUT_DIR))

    log_stage_end("STAGE 4: GENERATION & ASSEMBLY", {"pdf_path": pdf_path})
    return pdf_path


def main():
    parser = argparse.ArgumentParser(description="DDR Generator Pipeline")
    parser.add_argument("--stage1-only", action="store_true")
    parser.add_argument("--from-merged", type=str, default=None)
    parser.add_argument("--inspection", type=str, default=None)
    parser.add_argument("--thermal", type=str, default=None)
    args = parser.parse_args()

    logger.info("=" * 60)
    logger.info("DDR GENERATOR — Pipeline Start")
    logger.info("=" * 60)

    validate_or_exit()
    setup_tmp_directories(TMP_DIR, clear=not bool(args.from_merged))

    inspection_pdf = args.inspection or INSPECTION_PDF_PATH
    thermal_pdf = args.thermal or THERMAL_PDF_PATH

    try:
        if args.from_merged:
            # Skip to Stage 4
            logger.info(f"Loading merged report from: {args.from_merged}")
            merged_report = load_json(args.from_merged)
            pdf_path = run_stage_4(merged_report)
        else:
            # Full pipeline
            stage1 = run_stage_1(inspection_pdf, thermal_pdf)
            if args.stage1_only:
                logger.info("--stage1-only: stopping after Stage 1.")
                return

            stage2 = run_stage_2(stage1)
            merged_report = run_stage_3(stage1, stage2)
            pdf_path = run_stage_4(merged_report)

        logger.info("=" * 60)
        logger.info(f"✔ DDR GENERATED SUCCESSFULLY: {pdf_path}")
        logger.info("=" * 60)

    except Exception as e:
        log_stage_error("PIPELINE", e)
        logger.error("Pipeline failed. Temp files in tmp/ for debugging.")
        sys.exit(1)


if __name__ == "__main__":
    main()
