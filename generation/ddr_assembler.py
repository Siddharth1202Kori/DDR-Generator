"""
generation/ddr_assembler.py — Combines all sections into one ordered DDR content object.
"""

from utils.logger import get_logger

logger = get_logger(__name__)


def assemble_ddr(sections: dict, merged_report: dict) -> dict:
    pi = merged_report.get("property_info", {})
    cd = pi.get("client_details", {})
    sd = pi.get("site_description", {})

    address = cd.get("address") or sd.get("site_address") or ""
    inspector = cd.get("inspected_by") or "UrbanRoof Technical Team"
    report_date = cd.get("date_of_inspection") or ""
    report_id = cd.get("cse_number") or ""

    ddr = {
        "property_info": pi,
        "report_id": report_id,
        "report_date": report_date,
        "inspector": inspector,
        "client_address": address,

        "disclaimer": sections.get("disclaimer", ""),
        "section_1": sections.get("section_1", {}),
        "section_2": sections.get("section_2", {}),
        "section_3": sections.get("section_3", {}),
        "section_4": sections.get("section_4", {}),
        "section_5": sections.get("section_5", {}),
        "legal_disclaimer": sections.get("legal_disclaimer", ""),
    }

    logger.info("DDR assembled.")
    return ddr
