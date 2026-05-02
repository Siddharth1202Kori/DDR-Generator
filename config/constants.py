"""
config/constants.py — Delta-T thresholds, severity labels, area name mappings,
                      and JSON schema definitions.

All magic numbers and classification rules live here so they are easy to tune
without touching any processing logic.
"""

# ──────────────────────────────────────────────────────────────
# Thermal Severity Thresholds (delta_t in °C)
# ──────────────────────────────────────────────────────────────
DELTA_T_HIGH = 6.0
DELTA_T_MODERATE = 3.0

SEVERITY_LABELS = {
    "HIGH": "Active moisture ingress likely",
    "MODERATE": "Moisture present, monitoring needed",
    "LOW": "Minor temperature variation, possible early-stage dampness",
}


def classify_thermal_severity(delta_t: float) -> dict:
    """Classify a delta-T value into a severity level with interpretation."""
    if delta_t is None:
        return {"severity": "UNKNOWN", "interpretation": "Delta-T could not be calculated"}
    if delta_t >= DELTA_T_HIGH:
        return {"severity": "HIGH", "interpretation": SEVERITY_LABELS["HIGH"]}
    elif delta_t >= DELTA_T_MODERATE:
        return {"severity": "MODERATE", "interpretation": SEVERITY_LABELS["MODERATE"]}
    else:
        return {"severity": "LOW", "interpretation": SEVERITY_LABELS["LOW"]}


# ──────────────────────────────────────────────────────────────
# Combined Severity Scoring Rubric (Phase 3.4)
# ──────────────────────────────────────────────────────────────
INSPECTION_SEVERITY_SCORES = {
    "live_leakage": 3,
    "seepage": 3,
    "dampness_with_efflorescence": 2,
    "dampness": 1,
    "mild_dampness": 0.5,
}

THERMAL_SEVERITY_SCORES = {
    "HIGH": 3,
    "MODERATE": 2,
    "LOW": 1,
    "UNKNOWN": 0,
}

CONFLICT_BONUS = 1  # Added when conflicting signals detected

FINAL_SEVERITY_LABELS = {
    5: "CRITICAL — Immediate action required (within 7 days)",
    3: "HIGH — Urgent repairs needed (within 30 days)",
    1: "MODERATE — Plan repairs (within 90 days)",
    0: "LOW — Monitor regularly",
}


def get_final_severity_label(score: float) -> str:
    """Map a combined score to a human-readable severity label."""
    if score >= 5:
        return FINAL_SEVERITY_LABELS[5]
    elif score >= 3:
        return FINAL_SEVERITY_LABELS[3]
    elif score >= 1:
        return FINAL_SEVERITY_LABELS[1]
    else:
        return FINAL_SEVERITY_LABELS[0]


# ──────────────────────────────────────────────────────────────
# Area Name Normalization Map
# ──────────────────────────────────────────────────────────────
AREA_NAME_ALIASES = {
    "M.B": "Master Bedroom",
    "M.B.": "Master Bedroom",
    "MB": "Master Bedroom",
    "MBR": "Master Bedroom",
    "B.R": "Bedroom",
    "B.R.": "Bedroom",
    "BR": "Bedroom",
    "W.C": "Washroom/WC",
    "W.C.": "Washroom/WC",
    "WC": "Washroom/WC",
    "Toilet": "Washroom/WC",
    "Bathroom": "Washroom/WC",
    "K": "Kitchen",
    "Kit": "Kitchen",
    "Ext": "External Wall",
    "Ext.": "External Wall",
    "Bal": "Balcony",
    "Bal.": "Balcony",
}


def normalize_area_name(name: str) -> str:
    """Normalize abbreviations to full area names."""
    if not name:
        return name
    stripped = name.strip()
    return AREA_NAME_ALIASES.get(stripped, stripped)


# ──────────────────────────────────────────────────────────────
# Thermal Parser Regex Patterns
# ──────────────────────────────────────────────────────────────
THERMAL_REGEX_PATTERNS = {
    "hotspot": r'Hotspot\s*:\s*([\d.]+)\s*°C',
    "coldspot": r'Coldspot\s*:\s*([\d.]+)\s*°C',
    "emissivity": r'Emissivity\s*:\s*([\d.]+)',
    "reflected_temp": r'Reflected\s+temperature\s*:\s*([\d.]+)',
    "image_filename": r'Thermal\s+image\s*:\s*(\S+\.JPG)',
    "date": r'(\d{2}/\d{2}/\d{2,4})',
}

# ──────────────────────────────────────────────────────────────
# Image placeholder token patterns (Phase 4 matching)
# ──────────────────────────────────────────────────────────────
PHOTO_PLACEHOLDER_PATTERN = r'\[PHOTO_(\d+)\]'
THERMAL_PLACEHOLDER_PATTERN = r'\[THERMAL_(\d+)_(IR|VISUAL)\]'

# ──────────────────────────────────────────────────────────────
# JSON Schema for Inspection Extraction Validation (Phase 2.2)
# ──────────────────────────────────────────────────────────────
INSPECTION_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "property_info": {
            "type": "object",
            "properties": {
                "client_details": {
                    "type": "object",
                    "properties": {
                        "name": {"type": ["string", "null"]},
                        "address": {"type": ["string", "null"]},
                        "email": {"type": ["string", "null"]},
                        "contact": {"type": ["string", "null"]},
                        "cse_number": {"type": ["string", "null"]},
                        "date_of_enquiry": {"type": ["string", "null"]},
                        "date_of_inspection": {"type": ["string", "null"]},
                        "time_of_inspection": {"type": ["string", "null"]},
                        "inspected_by": {"type": ["string", "null"]}
                    }
                },
                "site_description": {
                    "type": "object",
                    "properties": {
                        "site_address": {"type": ["string", "null"]},
                        "year_of_construction": {"type": ["string", "null"]},
                        "age_of_building": {"type": ["string", "null"]},
                        "previous_repairs": {"type": ["string", "null"]}
                    }
                }
            },
        },
        "overall_score": {"type": ["number", "null"]},
        "flagged_items_count": {"type": ["integer", "null"]},
        "impacted_areas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "area_id": {"type": "integer"},
                    "area_name": {"type": "string"},
                    "negative_side": {
                        "type": "object",
                        "properties": {
                            "description": {"type": ["string", "null"]},
                            "photo_numbers": {"type": "array", "items": {"type": "integer"}},
                            "issues": {"type": "array", "items": {"type": "string"}},
                        },
                    },
                    "positive_side": {
                        "type": "object",
                        "properties": {
                            "description": {"type": ["string", "null"]},
                            "photo_numbers": {"type": "array", "items": {"type": "integer"}},
                            "issues": {"type": "array", "items": {"type": "string"}},
                        },
                    },
                },
                "required": ["area_id", "area_name"],
            },
        },
        "checklist_findings": {"type": "object"},
        "summary_table": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "point_no": {"type": "string"},
                    "impacted_area": {"type": "string"},
                    "exposed_area": {"type": "string"},
                },
            },
        },
    },
    "required": ["property_info", "impacted_areas"],
}
