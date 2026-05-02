"""
generation/section_generator.py — Builds all DDR sections matching Main DDR.pdf structure.
"""

import json
from pathlib import Path
from extraction.llm_client import call_llm
from utils.logger import get_logger, log_stage_start, log_stage_end

logger = get_logger(__name__)

SYSTEM_PROMPT = """You are a professional building diagnostics report writer for UrbanRoof.
Write clear, client-friendly language. Avoid unnecessary jargon.
CRITICAL RULES:
- Return ONLY valid JSON — no markdown fences, no explanations
- NEVER invent facts not in the provided data
- If a value is null, write "Not Available"
- Be concise but thorough"""

# ── Static checkbox templates per area type ──────────────────────────

BATHROOM_NEG_INPUTS = [
    ("Condition of leakage at adjacent walls",
     ["No leakage", "Dampness", "Seepage/ Mild Leakage (waterproofing)", "Live Leakage (plumbing)"]),
    ("Condition of leakage below floor of the bathroom",
     ["No leakage", "Dampness", "Seepage/ Mild Leakage (waterproofing)", "Live Leakage (plumbing)"]),
    ("Leakage during",
     ["Monsoon", "All time", "Not sure"]),
    ("Leakage due to concealed plumbing",
     ["Yes", "No", "Not sure"]),
    ("Leakage due to damage in Nahani trap/Brick bat coba under tile flooring",
     ["Yes", "No", "Not sure"]),
]

BATHROOM_POS_INPUTS = [
    ("Gaps/Blackish dirt observed in Tile joints",
     ["Yes", "No", "Not sure"]),
    ("Gaps around Nahani Trap joints",
     ["Yes", "No", "Not sure"]),
    ("Tiles broken/loosed anywhere",
     ["Yes", "No", "Not sure"]),
    ("Loose Plumbing joints/rust around joints & edges (Flush tank/shower/angle cock/bibcock, washbasin etc)",
     ["Yes", "No", "Not sure"]),
]

BALCONY_NEG_INPUTS = [
    ("Condition of leakage at adjacent walls",
     ["No leakage", "Dampness", "Seepage/ Mild Leakage (waterproofing)", "Live Leakage (plumbing)"]),
    ("Condition of leakage below floor of the balcony",
     ["No leakage", "Dampness", "Seepage/ Mild Leakage (waterproofing)", "Live Leakage (plumbing)"]),
    ("Leakage during",
     ["Monsoon", "All time", "Not sure"]),
    ("Leakage due to concealed plumbing",
     ["Yes", "No", "Not sure"]),
    ("Leakage due to damage in Nahani trap/Brick bat coba under tile flooring",
     ["Yes", "No", "Not sure"]),
]

BALCONY_POS_INPUTS = [
    ("Gaps/Blackish dirt observed in Tile joints",
     ["Yes", "No", "Not sure"]),
    ("Gaps around Nahani Trap joints",
     ["Yes", "No", "Not sure"]),
    ("Tiles broken/loosed anywhere",
     ["Yes", "No", "Not sure"]),
    ("Type of tile",
     ["Ceramic", "Marble", "Stone Tile", "Porcelain", "Concrete"]),
]

TERRACE_NEG_INPUTS = [
    ("Condition of leakage in ceiling below terrace slab",
     ["No leakage", "Dampness", "Seepage/ Mild Leakage (waterproofing)", "Live Leakage (plumbing)"]),
    ("Condition of leakage near ceiling & wall corner junction",
     ["No leakage", "Dampness", "Seepage/ Mild Leakage (waterproofing)", "Live Leakage (plumbing)"]),
    ("Season of leakage",
     ["Monsoon", "All time", "Not sure"]),
    ("Leakage due to concealed plumbing",
     ["Yes", "No", "Not sure"]),
]

TERRACE_POS_INPUTS = [
    ("Existing waterproofing system",
     ["Brick Bat coba", "China Mosaic", "Concrete screed",
      "Liquid applied chemical coating (Specify)", "Cement-sand low grade mortar",
      "Naked slab (No waterproofing at all)"]),
]

EXTERNAL_NEG_INPUTS = [
    ("Condition of leakage at interior side",
     ["No leakage", "Dampness", "Seepage/ Mild Leakage (waterproofing)", "Live Leakage (plumbing)"]),
    ("Leakage during",
     ["Monsoon", "All time", "Not sure"]),
    ("Leakage due to concealed plumbing",
     ["Yes", "No", "Not sure"]),
    ("Internal WC/Bathroom/Balcony leakages observed",
     ["Yes", "No", "Not sure"]),
]

EXTERNAL_POS_INPUTS = [
    ("Existing type of paint & manufacturer (specify)",
     ["No paint", "White wash", "Cement paint", "Semi-acrylic emulsion",
      "Acrylic emulsion", "Premium waterproof acrylic emulsion", "Textured paint", "Not sure"]),
]

AREA_TYPE_MAP = {
    "bathroom": ("BATHROOM", BATHROOM_NEG_INPUTS, BATHROOM_POS_INPUTS),
    "balcony": ("BALCONY", BALCONY_NEG_INPUTS, BALCONY_POS_INPUTS),
    "terrace": ("TERRACE", TERRACE_NEG_INPUTS, TERRACE_POS_INPUTS),
    "external wall": ("EXTERNAL WALL", EXTERNAL_NEG_INPUTS, EXTERNAL_POS_INPUTS),
}


def _detect_area_type(area_name: str) -> str:
    name = area_name.lower()
    if any(x in name for x in ["bathroom", "wc", "washroom", "toilet"]):
        return "bathroom"
    if "balcony" in name:
        return "balcony"
    if "terrace" in name or "roof" in name:
        return "terrace"
    if any(x in name for x in ["external", "exterior", "parapet", "wall"]):
        return "external wall"
    return "bathroom"  # default


def _issues_to_checked_options(issues: list, description: str, options: list) -> list:
    """Heuristically check options that match extracted issues/description."""
    text = " ".join(issues + [description or ""]).lower()
    result = []
    for opt in options:
        opt_l = opt.lower()
        checked = False
        if "no leakage" in opt_l:
            checked = "no leakage" in text and "dampness" not in text and "seepage" not in text
        elif "dampness" in opt_l:
            checked = "dampness" in text or "damp" in text
        elif "seepage" in opt_l or "mild leakage" in opt_l:
            checked = "seepage" in text or "mild leakage" in text or "mild seepage" in text
        elif "live leakage" in opt_l:
            checked = "live leakage" in text or "active leakage" in text
        elif "all time" in opt_l:
            checked = "all time" in text or "continuous" in text
        elif "monsoon" in opt_l:
            checked = "monsoon" in text or "rain" in text
        elif opt_l == "yes":
            # positive checkbox — check if any issue present
            checked = bool(issues)
        elif opt_l == "no":
            checked = not bool(issues)
        elif "ceramic" in opt_l:
            checked = "ceramic" in text
        elif "concrete screed" in opt_l:
            checked = "screed" in text or "ips" in text or "concrete" in text
        elif "semi-acrylic" in opt_l:
            checked = "semi-acrylic" in text or "emulsion" in text
        result.append({"text": opt, "checked": checked})
    return result


def _build_checkbox_section(area_name: str, neg_data: dict, pos_data: dict) -> dict:
    area_type = _detect_area_type(area_name)
    label, neg_tpl, pos_tpl = AREA_TYPE_MAP.get(area_type, AREA_TYPE_MAP["bathroom"])

    neg_issues = neg_data.get("issues", [])
    neg_desc = neg_data.get("description", "") or ""
    pos_issues = pos_data.get("issues", [])
    pos_desc = pos_data.get("description", "") or ""

    neg_inputs = []
    input_counter = 1
    for q_label, options in neg_tpl:
        neg_inputs.append({
            "number": f"Input 1.{input_counter}",
            "label": q_label,
            "options": _issues_to_checked_options(neg_issues, neg_desc, options)
        })
        input_counter += 1

    pos_inputs = []
    for q_label, options in pos_tpl:
        pos_inputs.append({
            "number": f"Input 1.{input_counter}",
            "label": q_label,
            "options": _issues_to_checked_options(pos_issues, pos_desc, options)
        })
        input_counter += 1

    return {
        "area_name": area_name,
        "area_type_label": label,
        "negative_inputs": neg_inputs,
        "positive_inputs": pos_inputs,
    }


def load_static_text(filename: str) -> str:
    path = Path(f"inputs/static_text/{filename}")
    if path.exists():
        return path.read_text()
    return "Content not provided."


# ── Section generators ────────────────────────────────────────────────

def generate_section_1_intro(merged_report: dict) -> dict:
    pi = merged_report.get("property_info", {})
    cd = pi.get("client_details", {})
    sd = pi.get("site_description", {})
    address = cd.get("address") or sd.get("site_address") or "the property"
    insp_date = cd.get("date_of_inspection") or "the inspection date"
    inspector = cd.get("inspected_by") or "UrbanRoof technical team"

    prompt = f"""Write Section 1 INTRODUCTION for a building Detailed Diagnosis Report.
Property address: {address}
Inspection date: {insp_date}
Inspected by: {inspector}

Return JSON:
{{
  "background": "2-3 sentences describing property owner approached UrbanRoof for health assessment, site investigation done on {insp_date} by {inspector}.",
  "objective": ["bullet 1", "bullet 2", "bullet 3", "bullet 4", "bullet 5"],
  "scope": "1-2 sentences on visual site inspection using Tapping Hammer, Crack gauge, IR Thermography, Moisture & pH meter."
}}"""
    result = call_llm(prompt=prompt, system_prompt=SYSTEM_PROMPT, expect_json=True)
    if not isinstance(result, dict):
        result = {}
    result.setdefault("background", f"Site investigation was carried out by the technical team of UrbanRoof Pvt Ltd on {insp_date}.")
    result.setdefault("objective", [
        "To facilitate detection of all possible flaws, problems & occurrences that might exist & analyze cause effects.",
        "To prioritize the immediate repair & protection measures to be taken if any.",
        "To evaluate possibly accurate scope of work for design estimate & cost analysis.",
        "Classification of recommendations & solutions based on existing flaws and precautionary measures.",
        "Tracking, record keeping during the life expectancy or the warranty period.",
    ])
    result.setdefault("scope", "Conducting visual site inspection using necessary assessment tools like Tapping Hammer, Crack gauge, IR Thermography, Moisture & pH meter.")
    return result


def generate_section_2_general_info(merged_report: dict) -> dict:
    pi = merged_report.get("property_info", {})
    cd = pi.get("client_details", {})
    sd = pi.get("site_description", {})

    client_rows = [
        {"label": "Customer Name", "value": cd.get("name") or "Not Available"},
        {"label": "Customer Full Address", "value": cd.get("address") or "Not Available"},
        {"label": "E-Mail Address", "value": cd.get("email") or "Not Available"},
        {"label": "Contact No.", "value": cd.get("contact") or "Not Available"},
        {"label": "Case No", "value": cd.get("cse_number") or "Not Available"},
        {"label": "Date of Enquiry", "value": cd.get("date_of_enquiry") or "Not Available"},
        {"label": "Date of Inspection", "value": cd.get("date_of_inspection") or "Not Available"},
        {"label": "Time of Inspection", "value": cd.get("time_of_inspection") or "Not Available"},
        {"label": "Inspected By", "value": cd.get("inspected_by") or "Not Available"},
    ]

    site_rows = [
        {"label": "Site Address", "value": sd.get("site_address") or cd.get("address") or "Not Available"},
        {"label": "Type of structure", "value": sd.get("structure_type") or "Not Available"},
        {"label": "Floors", "value": str(sd.get("floors") or "Not Available")},
        {"label": "Year of Construction", "value": sd.get("year_of_construction") or "Not Available"},
        {"label": "Age Building (years)", "value": sd.get("age_of_building") or "Not Available"},
        {"label": "Previous Structure Audit Done", "value": sd.get("previous_audit") or "Not Available"},
        {"label": "Previous Repairs", "value": sd.get("previous_repairs") or "Not Available"},
    ]

    return {"client_rows": client_rows, "site_rows": site_rows}


def generate_section_3(merged_report: dict) -> dict:
    areas = merged_report.get("areas", [])

    # Build per-area checkbox sections
    area_sections = []
    for area in areas:
        insp = area.get("inspection_data", {})
        neg = insp.get("negative_side", {}) or {}
        pos = insp.get("positive_side", {}) or {}
        area_sections.append(_build_checkbox_section(
            area.get("area_name", "Unknown"),
            neg, pos
        ))

    # Build leakage summary by area type
    area_type_summaries = {}
    for area in areas:
        insp = area.get("inspection_data", {})
        neg = insp.get("negative_side", {}) or {}
        pos = insp.get("positive_side", {}) or {}
        atype = _detect_area_type(area.get("area_name", ""))
        existing = area_type_summaries.get(atype, {"neg": [], "pos": []})
        existing["neg"].extend(neg.get("issues", []))
        existing["pos"].extend(pos.get("issues", []))
        existing["neg_desc"] = neg.get("description", "")
        existing["pos_desc"] = pos.get("description", "")
        area_type_summaries[atype] = existing

    summaries = {}
    for atype, data in area_type_summaries.items():
        parts = []
        if data.get("neg_desc"):
            parts.append(data["neg_desc"])
        elif data["neg"]:
            parts.append(". ".join(data["neg"]))
        if data.get("pos_desc"):
            parts.append(data["pos_desc"])
        elif data["pos"]:
            parts.append(". ".join(data["pos"]))
        summaries[atype] = " ".join(parts) if parts else "No issues observed."

    return {
        "area_sections": area_sections,
        "leakage_summaries": summaries,
    }


def generate_section_4_therapies(merged_report: dict) -> list:
    # Collect all unique issue types across areas
    all_issues = set()
    for area in merged_report.get("areas", []):
        insp = area.get("inspection_data", {})
        for side in ["negative_side", "positive_side"]:
            for issue in insp.get(side, {}).get("issues", []):
                all_issues.add(issue.lower())

    # Map issues to standard therapies
    therapies = []
    used = set()

    def add_therapy(title, text, key):
        if key not in used:
            used.add(key)
            therapies.append({"title": title, "text": text})

    if any(x in " ".join(all_issues) for x in ["tile", "grout", "joint", "gap"]):
        add_therapy(
            "BATHROOM & BALCONY GROUTING TREATMENT",
            "Clean the surface. Cut the joints into V shape with electric cutter, fill the joints using liquid polymer modified mortar made up of Dr. Fixit URP so that it will reach to the cracks developed below the tiles. After the initial set of grouts, clean the surface with a clean cloth. Further fill the RTM grout into the tile joints and patch the joints. Outlets and corners to be patched with PMM made of Dr. Fixit URP. Let the entire system air cure for 24-48 hours.",
            "grout"
        )

    if any(x in " ".join(all_issues) for x in ["plumb", "pipe", "outlet", "nahani"]):
        add_therapy(
            "PLUMBING",
            "Repairing existing damaged outlets if any & installing additional new outlets as required.",
            "plumb"
        )

    if any(x in " ".join(all_issues) for x in ["plaster", "crack", "hollow", "spall"]):
        add_therapy(
            "PLASTER WORK",
            "Clean & chip off the damaged and loose plaster portion etc. Moisten the surface and apply I coat of bonding coat using Dr. Fixit Pidicrete URP in the Ratio of (1:1) 1-part URP: 1-part cement. Before application of patch plaster. Providing and applying 20-25 mm thick sand faced cement plaster to external surfaces in two coats with first coat in 12-15 mm thick in ratio of 1:4 C.M when bond coat is tacky and second coat in 8-10 mm thick in C.M 1:4 finished in proper line and level. Add in both the coats shrinkage compensating integral waterproofing compound Dr. Fixit Lw+ 200 ml per bag of cement.",
            "plaster"
        )

    if any(x in " ".join(all_issues) for x in ["rcc", "reinforc", "structural", "corrosion", "rust"]):
        add_therapy(
            "RCC MEMBERS TREATMENT",
            "Cracks to be opened in V shape grove, filling with heavy duty polymer mortars. Any spalling of concrete is treated using heavy duty mortar such as Dr Fixit HB. Any exposed-corroded re-enforced steel to be treated using jacketing & support by following standardized strengthening of RCC members.",
            "rcc"
        )

    # If no specific issues matched, add generic grouting at minimum
    if not therapies:
        add_therapy(
            "SURFACE TREATMENT",
            "Clean the affected surface thoroughly. Apply appropriate waterproofing compound as recommended by UrbanRoof technical team based on site conditions. Allow adequate curing time before re-use.",
            "generic"
        )

    return therapies


def generate_section_4_summary_table(merged_report: dict) -> list:
    rows = []
    # Use extracted summary table if available
    extracted = merged_report.get("summary_table", [])
    if extracted:
        for i, row in enumerate(extracted):
            neg_pt = f"4.4.{i+1}"
            pos_pt = f"4.5.{i+1}"
            rows.append({
                "neg_point": neg_pt,
                "neg_desc": row.get("impacted_area", ""),
                "pos_point": pos_pt,
                "pos_desc": row.get("exposed_area", ""),
            })
    else:
        # Build from areas
        for i, area in enumerate(merged_report.get("areas", [])):
            insp = area.get("inspection_data", {})
            neg = insp.get("negative_side", {})
            pos = insp.get("positive_side", {})
            neg_desc = neg.get("description") or "; ".join(neg.get("issues", [])) or "N/A"
            pos_desc = pos.get("description") or "; ".join(pos.get("issues", [])) or "N/A"
            rows.append({
                "neg_point": f"4.4.{i+1}",
                "neg_desc": neg_desc,
                "pos_point": f"4.5.{i+1}",
                "pos_desc": pos_desc,
            })
    return rows


def generate_section_4_thermal_refs(merged_report: dict) -> list:
    refs = []
    counter = 1
    for area in merged_report.get("areas", []):
        thermal_readings = area.get("thermal_data", {}).get("thermal_readings", [])
        if not thermal_readings:
            continue
        area_name = area.get("area_name", "Unknown Area")
        insp = area.get("inspection_data", {})
        neg = insp.get("negative_side", {})
        neg_desc = neg.get("description") or "; ".join(neg.get("issues", [])) or ""
        caption = f"IMAGE {counter}: {neg_desc.upper() or 'THERMAL OBSERVATION'} — {area_name.upper()}"

        image_pairs = []
        for r in thermal_readings:
            delta = r.get("delta_t", 0)
            sev = r.get("severity", "LOW")
            description = (
                f"Thermal anomaly detected at {area_name}. "
                f"Temperature differential of {delta}°C observed (Hotspot: {r.get('hotspot_celsius')}°C, "
                f"Coldspot: {r.get('coldspot_celsius')}°C). "
                f"Severity: {sev} — {r.get('interpretation', '')}."
            )
            image_pairs.append({
                "visual_path": r.get("visual_image_path", ""),
                "ir_path": r.get("thermal_image_path", ""),
                "description": description,
                "reading_id": r.get("reading_id"),
            })

        refs.append({
            "sub_section": f"4.4.{counter}",
            "area_title": area_name.upper(),
            "caption": caption,
            "images": image_pairs,
        })
        counter += 1
    return refs


def generate_section_4_visual_refs(merged_report: dict) -> list:
    refs = []
    caption_map = merged_report.get("caption_map", {})
    counter = 1

    for area in merged_report.get("areas", []):
        insp = area.get("inspection_data", {})
        area_name = area.get("area_name", "Unknown Area")
        pos = insp.get("positive_side", {})
        pos_desc = pos.get("description") or "; ".join(pos.get("issues", [])) or ""
        photo_numbers = list(set(
            pos.get("photo_numbers", []) +
            insp.get("negative_side", {}).get("photo_numbers", [])
        ))

        image_paths = []
        for pnum in sorted(photo_numbers)[:4]:  # max 4 per area
            key = f"Photo {pnum}"
            info = caption_map.get(key, {})
            path = info.get("path", "")
            if path and Path(path).exists():
                image_paths.append(path)

        if not image_paths:
            continue

        caption = f"IMAGE {counter}: {pos_desc.upper() or 'VISUAL OBSERVATION'} — {area_name.upper()}"
        refs.append({
            "sub_section": f"4.5.{counter}",
            "area_title": area_name.upper(),
            "description": pos_desc,
            "caption": caption,
            "image_paths": image_paths,
        })
        counter += 1
    return refs


def generate_all_sections(merged_report: dict) -> dict:
    log_stage_start("4.1 Section Generation", {})
    sections = {}

    logger.info("Generating Section 1: Introduction...")
    sections["section_1"] = generate_section_1_intro(merged_report)

    logger.info("Building Section 2: General Information...")
    sections["section_2"] = generate_section_2_general_info(merged_report)

    logger.info("Building Section 3: Visual Observations...")
    sections["section_3"] = generate_section_3(merged_report)

    logger.info("Building Section 4: Analysis & Suggestions...")
    sections["section_4"] = {
        "therapies": generate_section_4_therapies(merged_report),
        "summary_table": generate_section_4_summary_table(merged_report),
        "thermal_refs": generate_section_4_thermal_refs(merged_report),
        "visual_refs": generate_section_4_visual_refs(merged_report),
        "further_possibilities": (
            "If the identified issues are not addressed promptly, the moisture ingress will continue "
            "to damage structural members, plaster, and interior finishes. Over time, this can lead to "
            "corrosion of reinforcement steel, structural weakening, and significantly higher repair costs. "
            "Early intervention is strongly recommended to prevent escalation of current defects."
        ),
        # Keep old keys for pdf_builder compatibility
        "thermal_images": [],
        "real_images": [],
    }

    logger.info("Loading static text...")
    sections["section_5"] = {"limitations": load_static_text("limitations.txt")}
    sections["legal_disclaimer"] = load_static_text("legal_description.txt")
    sections["disclaimer"] = (
        "This property inspection is not an exhaustive inspection of the structure, systems, or components — "
        "the inspection may not reveal all deficiencies. A health checkup helps to reduce some of the risk "
        "involved in the property/structure & premises, but it cannot eliminate these risks, nor can the "
        "inspection anticipate future events or changes in performance due to changes in use or occupancy.\n\n"
        "It is recommended that you obtain as much information as is available about this property/structure, "
        "including any owners disclosures, previous inspection reports, engineering reports, building/remodeling "
        "permits, and reports performed for or by relocation companies, municipal inspection departments, lenders, "
        "insurers, and appraisers. You should also attempt to determine whether repairs, renovation, remodeling, "
        "additions, or other such activities have taken place at this property.\n\n"
        "An inspection addresses only those components and conditions that are present, visible, and accessible "
        "at the time of the inspection. The inspector is not required to move furnishings or stored items. "
        "The inspection does NOT imply insurability or warrantability of the structure or its components.\n\n"
        "The inspection of this property is subject to limitations and conditions set out in this Report."
    )

    log_stage_end("4.1 Section Generation", {})
    return sections
