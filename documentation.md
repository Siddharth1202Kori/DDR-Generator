# DDR Generator — Detailed Documentation

## Table of Contents

1. [Overview](#overview)
2. [How to Use](#how-to-use)
3. [File Structure](#file-structure)
4. [Architecture](#architecture)
5. [Pipeline Stages — How Each Layer Works](#pipeline-stages)
   - [Stage 1: Ingestion](#stage-1-ingestion)
   - [Stage 2: Extraction (LLM)](#stage-2-extraction)
   - [Stage 3: Merging](#stage-3-merging)
   - [Stage 4: Generation & PDF Build](#stage-4-generation)
6. [Tools & Dependencies](#tools--dependencies)
7. [Configuration Reference](#configuration-reference)
8. [Intermediate Data Schemas](#intermediate-data-schemas)
9. [Template System](#template-system)
10. [Extending the System](#extending-the-system)

---

## Overview

DDR Generator is an automated pipeline that converts two raw PDF inputs — a field inspection report and a thermal imaging report — into a fully-formatted, brand-compliant **Detailed Diagnosis Report (DDR)** PDF for UrbanRoof.

**Inputs:**
- `Sample_Report.pdf` — field inspector's handwritten/typed notes, photos, checklist findings
- `Thermal_Images.pdf` — FLIR thermal camera output: IR image + visual photo per page + temperature metadata

**Output:**
- A ~50-page branded PDF (`outputs/DDR_Aligned_<timestamp>.pdf`) containing:
  - Cover page, Welcome/About Us, Disclaimer, Table of Contents
  - Section 1: Introduction (Background, Objective, Scope, Tools)
  - Section 2: General Information (Client table, Site description table)
  - Section 3: Visual Observation — per-area checkbox-format inputs (Negative + Positive side)
  - Section 4: Analysis & Suggestions (Therapies, Further Possibilities, Summary Table, Thermal Refs, Visual Refs)
  - Section 5: Limitation Note
  - Legal Disclaimer

---

## How to Use

### 1. Prerequisites

```bash
# Python 3.10+
python --version

# Create and activate virtual environment
python -m venv .venv
source .venv/bin/activate        # macOS/Linux
.venv\Scripts\activate           # Windows

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment

Copy `.env.example` to `.env` and fill in values:

```bash
cp .env.example .env
```

```ini
# .env
GROQ_API_KEY=your-groq-api-key-here        # Required — get from console.groq.com
INSPECTION_PDF_PATH=./inputs/Sample_Report.pdf
THERMAL_PDF_PATH=./inputs/Thermal_Images.pdf
OUTPUT_DIR=./outputs
LLM_MODEL=llama3-70b-8192
LLM_MAX_RETRIES=5
LLM_RETRY_BACKOFF_BASE=4
MIN_IMAGE_SIZE=100
BLANK_PAGE_CHAR_THRESHOLD=20
```

### 3. Place Input Files

```
inputs/
├── Sample_Report.pdf       ← Inspection report PDF
└── Thermal_Images.pdf      ← FLIR thermal camera PDF
```

### 4. Run the Pipeline

**Full pipeline (all 4 stages):**
```bash
.venv/bin/python main.py
```

**Stage 1 only (ingestion — extract text + images, no LLM calls):**
```bash
.venv/bin/python main.py --stage1-only
```

**Skip to Stage 4 using a saved merged report (fast re-generation, no LLM):**
```bash
.venv/bin/python main.py --from-merged tmp/merged_report.json
```

**Override input file paths at runtime:**
```bash
.venv/bin/python main.py --inspection /path/to/report.pdf --thermal /path/to/thermal.pdf
```

### 5. Output

Generated PDF is saved to:
```
outputs/DDR_Aligned_<YYYYMMDD>_<HHMMSS>.pdf
```

A run log is saved alongside:
```
outputs/run_<YYYYMMDD>_<HHMMSS>.log
```

Intermediate checkpoints are in `tmp/` and are cleared at the start of each full pipeline run (but preserved when using `--from-merged`).

---

## File Structure

```
ddr-generator/
│
├── main.py                          # Pipeline entry point — CLI + stage orchestrator
│
├── .env                             # Environment variables (not committed)
├── .env.example                     # Template for .env
├── requirements.txt                 # Python dependencies
│
├── config/
│   ├── settings.py                  # Loads .env, exposes all config as Python vars
│   └── constants.py                 # Thermal thresholds, severity labels, area aliases,
│                                    #   JSON schema for LLM output validation
│
├── ingestion/                       # Stage 1: PDF → raw data
│   ├── pdf_reader.py                # PyMuPDF text extraction per page
│   ├── image_extractor.py           # PyMuPDF image extraction (inspection + thermal)
│   ├── caption_mapper.py            # Associates photo captions with image positions
│   └── thermal_parser.py            # Regex parser for FLIR thermal page data
│
├── extraction/                      # Stage 2: raw text → structured JSON via LLM
│   ├── llm_client.py                # Groq API wrapper: retry logic, JSON enforcement,
│   │                                #   chunked processing for long texts
│   ├── inspection_extractor.py      # Extracts property info + impacted areas from text
│   ├── thermal_extractor.py         # Infers which thermal readings belong to which area
│   └── prompts/
│       ├── inspection_extraction.txt  # LLM prompt for inspection data extraction
│       ├── thermal_extraction.txt     # LLM prompt for thermal area inference
│       └── area_matching.txt          # LLM prompt for area name matching
│
├── merging/                         # Stage 3: combine, deduplicate, calculate severity
│   ├── merger.py                    # Orchestrates all merging steps, saves checkpoint
│   ├── area_matcher.py              # 3-layer fuzzy matching: sequence → filename → LLM
│   ├── deduplicator.py              # Remove duplicate issues within an area
│   ├── conflict_detector.py         # Detect contradictions (e.g., "no leak" + IR anomaly)
│   └── severity_calculator.py       # Combined score from inspection + thermal signals
│
├── generation/                      # Stage 4a: merged JSON → section data structures
│   ├── section_generator.py         # Builds all DDR sections (checkboxes, refs, text)
│   ├── ddr_assembler.py             # Combines sections into single ddr_content dict
│   └── prompts/                     # LLM prompt templates for section text generation
│       ├── property_summary.txt
│       ├── area_observations.txt
│       ├── recommended_actions.txt
│       ├── severity_assessment.txt
│       ├── root_cause.txt
│       ├── additional_notes.txt
│       └── missing_info.txt
│
├── report/                          # Stage 4b: ddr_content → PDF
│   ├── pdf_builder.py               # WeasyPrint HTML→PDF builder
│   ├── image_mapper.py              # Builds path lookup: placeholder token → file path
│   ├── docx_builder.py              # (Legacy) python-docx builder, not used in main flow
│   └── templates/
│       ├── ddr_template.html        # Jinja2 HTML template — full report structure
│       └── style.css                # UrbanRoof brand CSS (colors, layout, page rules)
│
├── validation/                      # Input validation utilities
│   ├── validator.py                 # Validates merged report against expected schema
│   ├── conflict_rules.py            # Rules for flagging contradictory data
│   └── missing_info_checker.py      # Flags fields that are null/empty
│
├── utils/
│   ├── logger.py                    # Structured logger with stage start/end helpers
│   ├── file_utils.py                # save_json, load_json, generate_output_filename
│   ├── json_utils.py                # safe_json_parse, strip markdown fences
│   ├── image_utils.py               # Image resize, perceptual hash helpers
│   └── text_utils.py                # Text normalization, truncation helpers
│
├── inputs/
│   ├── Sample_Report.pdf            # Input: inspection report
│   ├── Thermal_Images.pdf           # Input: FLIR thermal PDF
│   └── static_text/
│       ├── limitations.txt          # Static Section 5 text
│       └── legal_description.txt    # Static Legal Disclaimer text
│
├── tmp/                             # Auto-created, cleared each full run
│   ├── inspection_extracted.json    # Stage 2 output: structured inspection data
│   ├── thermal_area_inference.json  # Stage 2 output: LLM thermal→area mappings
│   ├── merged_report.json           # Stage 3 output: final merged data (checkpoint)
│   ├── generated_sections.json      # Stage 4 output: all section dicts
│   ├── inspection_images/           # Extracted images from inspection PDF
│   └── thermal_images/              # Extracted IR + visual images from thermal PDF
│
├── outputs/                         # Final PDFs and logs
│   └── DDR_Aligned_<ts>.pdf
│
└── sample_DDR/
    └── Main DDR.pdf                 # Reference target for layout/design
```

---

## Architecture

The system is a **linear 4-stage pipeline**. Each stage transforms data and passes it to the next. Two checkpoint files (`merged_report.json`, `generated_sections.json`) allow partial re-runs.

```
┌─────────────────────────────────────────────────────────────────────┐
│                         INPUT LAYER                                  │
│   Sample_Report.pdf          Thermal_Images.pdf                      │
│   (inspection notes,         (FLIR IR + visual pairs,                │
│    photos, checklist)         temperature metadata)                  │
└──────────────────┬──────────────────────────┬───────────────────────┘
                   │                          │
                   ▼                          ▼
┌─────────────────────────────────────────────────────────────────────┐
│  STAGE 1: INGESTION  (ingestion/)                                    │
│                                                                      │
│  pdf_reader        → page text dict                                  │
│  image_extractor   → inspection images  /  thermal IR+visual pairs  │
│  caption_mapper    → photo caption → image index associations        │
│  thermal_parser    → hotspot/coldspot/delta_T + severity per page   │
└──────────────────────────────────────┬──────────────────────────────┘
                                       │ stage1 dict
                                       ▼
┌─────────────────────────────────────────────────────────────────────┐
│  STAGE 2: EXTRACTION  (extraction/)                                  │
│                                                                      │
│  inspection_extractor  + Groq LLM  → property_info, impacted_areas  │
│  thermal_extractor     + Groq LLM  → area_mappings for readings     │
│                                                                      │
│  Saves: tmp/inspection_extracted.json                                │
│         tmp/thermal_area_inference.json                              │
└──────────────────────────────────────┬──────────────────────────────┘
                                       │ stage2 dict
                                       ▼
┌─────────────────────────────────────────────────────────────────────┐
│  STAGE 3: MERGING  (merging/)                                        │
│                                                                      │
│  area_matcher      → thermal readings assigned to inspection areas   │
│  deduplicator      → remove duplicate issues per area               │
│  conflict_detector → flag contradictory signals                     │
│  severity_calc     → combined score per area                        │
│                                                                      │
│  Saves: tmp/merged_report.json  ← CHECKPOINT                        │
└──────────────────────────────────────┬──────────────────────────────┘
                                       │ merged_report
                                       ▼
┌─────────────────────────────────────────────────────────────────────┐
│  STAGE 4: GENERATION  (generation/ + report/)                        │
│                                                                      │
│  section_generator  → builds section_1..5 dicts with checkboxes,   │
│                        therapy text, thermal_refs, visual_refs       │
│  ddr_assembler      → combines into single ddr_content dict         │
│  image_mapper       → resolves placeholder tokens → file:// paths   │
│  pdf_builder        → Jinja2 render → WeasyPrint → PDF              │
│                                                                      │
│  Saves: tmp/generated_sections.json                                  │
│  Output: outputs/DDR_Aligned_<ts>.pdf                                │
└─────────────────────────────────────────────────────────────────────┘
```

---

## Pipeline Stages

### Stage 1: Ingestion

**Module:** `ingestion/`  
**Entry:** `main.py → run_stage_1()`

Converts both PDFs from binary to usable in-memory data without any LLM calls.

#### 1.1 PDF Text Extraction (`pdf_reader.py`)

Uses **PyMuPDF** (`fitz`) to extract text page-by-page from both PDFs. Returns:
```python
{
    "full_text": "...",          # all pages joined
    "pages": [
        {"page": 1, "text": "...", "char_count": 800, "skipped": False},
        ...
    ],
    "total_pages": 23
}
```
Pages with fewer than `BLANK_PAGE_CHAR_THRESHOLD` (default 20) characters are marked `skipped: True`.

#### 1.2 Image Extraction (`image_extractor.py`)

Two separate functions handle the two different PDFs:

**Inspection images** (`extract_images_from_pdf`):
- Iterates all PDF XObjects per page
- Filters out images smaller than `MIN_IMAGE_SIZE` × `MIN_IMAGE_SIZE` pixels (default 100×100)
- Converts all images to PNG via Pillow for consistency
- Saves to `tmp/inspection_images/page{N}_img{M}.png`
- Returns `image_index` (list with page, path, dimensions) and `page_image_map`

**Thermal images** (`extract_thermal_images_from_pdf`):
- FLIR PDFs embed the same template icons on every page as global XObjects
- Uses `page.get_image_rects(xref)` to find only images **rendered on that specific page** with bounding box > 200×200 px
- Sorts found images by Y position: top image = IR thermal, bottom image = visual reference photo
- Saves as `tmp/thermal_images/page{N}_ir.png` and `tmp/thermal_images/page{N}_visual.png`

#### 1.3 Caption Mapping (`caption_mapper.py`)

Associates text captions near images in the inspection PDF (e.g., "Photo 1: Dampness at Hall wall") with their extracted image file paths. Uses bounding box proximity — text blocks within a threshold distance below an image rect are considered its caption.

#### 1.4 Thermal Parsing (`thermal_parser.py`)

Applies regex patterns from `config/constants.py` to each thermal page's text:
- Extracts: hotspot °C, coldspot °C, emissivity, reflected temperature, image filename, date
- Calculates `delta_T = hotspot - coldspot` in Python (not LLM)
- Classifies severity:
  - `delta_T >= 6.0°C` → **HIGH** — Active moisture ingress likely
  - `delta_T >= 3.0°C` → **MODERATE** — Moisture present, monitoring needed
  - `delta_T < 3.0°C` → **LOW** — Minor variation
- Pages where hotspot/coldspot can't be extracted are marked `parse_status: FAILED` and raw text is preserved
- Maps `page_images[0]` → `thermal_image_path`, `page_images[1]` → `visual_image_path`

---

### Stage 2: Extraction

**Module:** `extraction/`  
**Entry:** `main.py → run_stage_2()`

Sends text to Groq LLM and parses the response into validated JSON structures.

#### LLM Client (`llm_client.py`)

Wraps the **Groq API** (model: `llama3-70b-8192` by default) with:

- **Retry logic:** Up to `LLM_MAX_RETRIES` attempts with exponential backoff (`base^attempt` seconds)
- **JSON enforcement:** Strips markdown code fences, tries `safe_json_parse`. If invalid, sends a second "repair" call asking the LLM to fix its own output
- **Chunked processing** (`call_llm_chunked`): Splits long texts on section headers (e.g., "Impacted Area 1", "Section 2") into `~12,000 token` chunks, processes each, then merges results
- **Rate limiting:** 1.5s sleep after each successful call to avoid Groq rate limits
- Temperature set to `0.0` for deterministic output

#### Inspection Extraction (`inspection_extractor.py`)

Sends inspection full text to LLM with a structured prompt, expecting JSON matching `INSPECTION_JSON_SCHEMA`:

```python
{
    "property_info": {
        "client_details": {
            "name", "address", "email", "contact",
            "cse_number", "date_of_enquiry", "date_of_inspection",
            "time_of_inspection", "inspected_by"
        },
        "site_description": {
            "site_address", "year_of_construction",
            "age_of_building", "previous_repairs"
        }
    },
    "impacted_areas": [
        {
            "area_id": 1,
            "area_name": "Hall",
            "negative_side": {
                "description": "...",
                "photo_numbers": [1, 2],
                "issues": ["Dampness at skirting", ...]
            },
            "positive_side": { ... }
        },
        ...
    ],
    "summary_table": [
        {"point_no": "4.4.1", "impacted_area": "Hall", "exposed_area": "Common Bathroom"},
        ...
    ]
}
```

Schema validation runs via `jsonschema`. If validation fails, the raw LLM output is still used with a logged warning.

#### Thermal Area Inference (`thermal_extractor.py`)

Sends thermal readings (reading IDs, filenames, severities) plus inspection area names to LLM. LLM suggests which area each thermal reading belongs to:

```python
{
    "area_mappings": [
        {"reading_id": 1, "suggested_area": "Hall", "confidence": "HIGH"},
        ...
    ]
}
```

This output is used in Stage 3 as Layer 3 of area matching.

---

### Stage 3: Merging

**Module:** `merging/`  
**Entry:** `main.py → run_stage_3()` → `merger.py → merge_all()`

Combines inspection data with thermal readings, removes noise, calculates final severity per area.

#### Area Matching (`area_matcher.py`)

Three-layer strategy runs in sequence:

**Layer 1 — Sequence Matching:**  
Divides thermal readings proportionally across inspection areas by order. If 30 readings and 7 areas → ~4 readings per area. Simple but reliable when both PDFs cover areas in the same order.

**Layer 2 — Filename Heuristic:**  
Groups thermal readings by FLIR image filename numbers (e.g., `IR_0001.JPG`, `IR_0002.JPG` → same cluster). Consecutive numbers within a gap of 5 are in the same cluster.

**Layer 3 — LLM Confirmation:**  
Compares each reading's Layer 1 area assignment against the LLM-suggested area from Stage 2. If they agree → `confidence: HIGH`. If they disagree → `confidence: LOW` with a warning logged.

#### Deduplication (`deduplicator.py`)

Removes duplicate issue strings within an area's negative_side and positive_side lists using fuzzy matching (RapidFuzz token set ratio). Threshold: 85% similarity.

#### Conflict Detection (`conflict_detector.py`)

Flags contradictory signals, e.g.:
- Inspection says "No leakage" but thermal shows HIGH severity
- Multiple conflicting severity assessments for the same area

Conflicts are stored in `merged_report.conflicts` for use in severity scoring.

#### Severity Calculation (`severity_calculator.py`)

Combines scores using `config/constants.py` scoring rubric:

| Signal | Score |
|--------|-------|
| Live leakage / seepage (inspection) | 3 |
| Dampness with efflorescence | 2 |
| Dampness | 1 |
| Mild dampness | 0.5 |
| Thermal HIGH | 3 |
| Thermal MODERATE | 2 |
| Thermal LOW | 1 |
| Conflict detected | +1 bonus |

Final labels:
- Score ≥ 5 → CRITICAL (within 7 days)
- Score ≥ 3 → HIGH (within 30 days)
- Score ≥ 1 → MODERATE (within 90 days)
- Score < 1 → LOW (monitor)

#### Checkpoint

`merger.py` saves `tmp/merged_report.json` after all merging steps. This is the input to `--from-merged` for fast re-generation without re-running Stages 1–3.

---

### Stage 4: Generation

**Module:** `generation/` + `report/`  
**Entry:** `main.py → run_stage_4()`

#### Section Generation (`section_generator.py`)

Builds Python dicts for each report section from the merged report. LLM is used for narrative text; checkbox states are inferred deterministically.

**Section 1 — Introduction:**
LLM generates background, objectives list, scope of work from property_info + area names.

**Section 2 — General Information:**
Extracts client table rows and site description rows from `merged_report.property_info`.

**Section 3 — Visual Observation & Readings:**
Per area, the system:
1. Detects area type from name: `bathroom/wc/washroom/toilet`, `balcony`, `terrace`, or `external wall`
2. Loads the appropriate checkbox template (e.g., `BATHROOM_NEG_INPUTS`, `BATHROOM_POS_INPUTS`)
3. Calls `_issues_to_checked_options()` — heuristically checks options whose keywords appear in the area's extracted issues/description text (e.g., if "dampness" is in issues → check "Dampness" option)
4. Generates leakage summary text per area type

**Section 4 — Analysis & Suggestions:**
- `therapies`: LLM generates recommended treatments per area based on issues + severity
- `further_possibilities`: LLM text on consequences of delayed action
- `summary_table`: Maps inspection `summary_table` rows to `{neg_point, neg_desc, pos_point, pos_desc}` format
- `thermal_refs`: Builds list of `{sub_section, area_title, caption, images: [{visual_path, ir_path, description}]}` — one entry per area, containing all thermal reading image pairs for that area
- `visual_refs`: Builds list of `{sub_section, area_title, description, caption, image_paths: [...]}` — groups inspection photos by area's positive-side photo numbers

**Section 5 — Limitations:**
Reads `inputs/static_text/limitations.txt` verbatim.

**Legal Disclaimer:**
Reads `inputs/static_text/legal_description.txt` verbatim.

#### DDR Assembly (`ddr_assembler.py`)

Combines all sections into the final `ddr_content` dict passed to the template:

```python
{
    "property_info": {...},
    "report_id": "CSE-001",
    "report_date": "27.09.2022",
    "inspector": "Krushna & Mahesh",
    "client_address": "...",
    "disclaimer": "...",
    "section_1": {"background": "...", "objective": [...], "scope": "..."},
    "section_2": {"client_rows": [...], "site_rows": [...]},
    "section_3": {
        "leakage_summaries": {"bathroom": "...", "external wall": "..."},
        "area_sections": [
            {
                "area_name": "Hall",
                "area_type_label": "BATHROOM",
                "negative_inputs": [
                    {"number": "1.1", "label": "Condition of leakage...",
                     "options": [{"text": "Dampness", "checked": True}, ...]},
                    ...
                ],
                "positive_inputs": [...]
            },
            ...
        ]
    },
    "section_4": {
        "therapies": [...],
        "further_possibilities": "...",
        "summary_table": [...],
        "thermal_refs": [...],
        "visual_refs": [...]
    },
    "section_5": {"limitations": "..."},
    "legal_disclaimer": "..."
}
```

#### Image Mapping (`report/image_mapper.py`)

Builds a lookup dict from placeholder tokens (e.g., `PHOTO_1`, `THERMAL_1_IR`) to absolute file paths. Used by the legacy `real_images` / `thermal_images` path in `pdf_builder.py`. The new `thermal_refs` / `visual_refs` structures carry absolute paths directly from `section_generator.py`.

#### PDF Building (`report/pdf_builder.py`)

1. **Path validation:** Walks all `thermal_refs.images[].visual_path/ir_path` and `visual_refs[].image_paths`, blanks out any path that no longer exists on disk
2. **Jinja2 render:** Loads `report/templates/ddr_template.html`, renders with `ddr_content` dict
3. **WeasyPrint:** Converts HTML string to PDF with `base_url=template_dir` so relative CSS/font references resolve. Saves to `outputs/DDR_Aligned_<ts>.pdf`

---

## Tools & Dependencies

| Library | Version | Purpose |
|---------|---------|---------|
| **PyMuPDF** (`fitz`) | ≥1.24.0 | PDF text + image extraction, bounding box queries |
| **Groq** | ≥0.5.0 | LLM API client — sends prompts to `llama3-70b-8192` |
| **Jinja2** | ≥3.1.0 | HTML templating for the report layout |
| **WeasyPrint** | ≥61.0 | HTML+CSS → PDF conversion |
| **python-docx** | ≥1.1.0 | Legacy DOCX builder (not used in main flow) |
| **RapidFuzz** | ≥3.6.0 | Fuzzy string matching for deduplication and area name comparison |
| **jsonschema** | ≥4.21.0 | Validates LLM JSON output against `INSPECTION_JSON_SCHEMA` |
| **python-dotenv** | ≥1.0.0 | Loads `.env` file into environment |
| **Pillow** | ≥10.2.0 | Image format normalization (raw bytes → PNG) |
| **imagehash** | ≥4.3.0 | Perceptual hashing for image deduplication in legacy code path |

**External system dependency:**
- **Groq API** account — free tier at [console.groq.com](https://console.groq.com). The API key goes in `.env` as `GROQ_API_KEY`.

---

## Configuration Reference

All config lives in `config/settings.py` (loaded from `.env`) and `config/constants.py` (hardcoded thresholds).

### settings.py — Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `GROQ_API_KEY` | — | Required. Groq API key |
| `INSPECTION_PDF_PATH` | `./inputs/Sample_Report.pdf` | Path to inspection PDF |
| `THERMAL_PDF_PATH` | `./inputs/Thermal_Images.pdf` | Path to thermal PDF |
| `OUTPUT_DIR` | `./outputs` | Directory for generated PDFs |
| `LLM_MODEL` | `llama3-70b-8192` | Groq model name |
| `LLM_MAX_RETRIES` | `5` | Max LLM call retry attempts |
| `LLM_RETRY_BACKOFF_BASE` | `4` | Exponential backoff base (seconds) |
| `MIN_IMAGE_SIZE` | `100` | Minimum pixel dimension for image extraction |
| `BLANK_PAGE_CHAR_THRESHOLD` | `20` | Chars below which a page is considered blank |

### constants.py — Thermal Thresholds

| Constant | Value | Effect |
|----------|-------|--------|
| `DELTA_T_HIGH` | `6.0°C` | ΔT ≥ 6.0 → severity HIGH |
| `DELTA_T_MODERATE` | `3.0°C` | ΔT ≥ 3.0 → severity MODERATE |

To adjust severity classification, change only these two values — all downstream scoring picks up the change automatically.

### Branding Colors (style.css)

| Color | Hex | Usage |
|-------|-----|-------|
| Dark Navy | `#1A2A3A` | Header bars, table headers, section titles |
| Orange-Gold | `#E8890C` | Section dividers, cover accent, logo text |
| Green | `#00A651` | Top/bottom rule lines, footer URL |
| Dark Cover | `#2C2C2C` | Cover page and welcome page background |

---

## Intermediate Data Schemas

### `tmp/merged_report.json` (Stage 3 checkpoint)

```json
{
  "property_info": {
    "client_details": { "name": null, "date_of_inspection": "27.09.2022", "inspected_by": "Krushna & Mahesh", ... },
    "site_description": { "previous_repairs": "No", ... }
  },
  "areas": [
    {
      "area_name": "Hall",
      "area_id": 1,
      "inspection_data": {
        "negative_side": { "description": "...", "issues": ["Dampness at skirting"], "photo_numbers": [1, 2] },
        "positive_side": { "description": "...", "issues": ["Tile hollowness"], "photo_numbers": [3] }
      },
      "thermal_data": {
        "thermal_readings": [
          {
            "reading_id": 1,
            "hotspot_celsius": 28.8, "coldspot_celsius": 23.4, "delta_t": 5.4,
            "severity": "MODERATE",
            "thermal_image_path": "/abs/path/tmp/thermal_images/page1_ir.png",
            "visual_image_path": "/abs/path/tmp/thermal_images/page1_visual.png"
          }
        ]
      },
      "combined_severity": "HIGH — Urgent repairs needed (within 30 days)",
      "match_confidence": "HIGH"
    }
  ],
  "conflicts": [],
  "summary_table": [
    {"point_no": "4.4.1", "impacted_area": "Hall", "exposed_area": "Common Bathroom"}
  ],
  "caption_map": { "1": { "path": "/abs/path/page1_img0.png", "caption": "Photo 1: Hall dampness" } }
}
```

---

## Template System

### `report/templates/ddr_template.html`

Jinja2 template. Key patterns:

**Macros** (reusable components):
```jinja
{% macro page_header() %}   ← logo box + dark header bar + diagonal stripe
{% macro page_footer() %}   ← green line + URL + brand name
```

**Named page CSS** — cover and welcome pages use `page: cover` / `page: welcome` in CSS, which maps to `@page cover { margin: 0; }` giving them full 297mm A4 height without the standard 18/20mm margins.

**Checkbox rendering:**
```jinja
{% if opt.checked %}
  <span class="cb-checked">&#9746;</span>   ← ☒ checked box
{% else %}
  <span class="cb-empty">&#9744;</span>      ← ☐ empty box
{% endif %}
```

**Section 3 counter** — Jinja2 doesn't allow mutable variables in loops by default. Uses namespace:
```jinja
{% set ns = namespace(sec_num=2) %}
{% for area_sec in ddr.section_3.area_sections %}
  3.{{ ns.sec_num }} NEGATIVE SIDE...
  {% set ns.sec_num = ns.sec_num + 1 %}
  3.{{ ns.sec_num }} POSITIVE SIDE...
  {% set ns.sec_num = ns.sec_num + 1 %}
{% endfor %}
```

**Thermal image pairs:**
```jinja
{% for img_pair in ref.images %}
<div class="thermal-pair-box">
  <div class="thermal-img-cell">
    <img src="file://{{ img_pair.visual_path }}" class="thermal-img">
    <p class="img-subcaption">VISUAL</p>
  </div>
  <div class="thermal-img-cell">
    <img src="file://{{ img_pair.ir_path }}" class="thermal-img">
    <p class="img-subcaption">IR THERMAL</p>
  </div>
</div>
```

WeasyPrint requires `file://` prefix for local image paths in HTML strings.

---

## Extending the System

### Change the LLM model

In `.env`:
```ini
LLM_MODEL=llama3-8b-8192    # faster/cheaper
LLM_MODEL=mixtral-8x7b-32768  # larger context window
```

### Add a new area type (checkbox template)

In `generation/section_generator.py`:

1. Add input template lists:
```python
KITCHEN_NEG_INPUTS = [
    ("Condition of drain pipe", ["No issue", "Clogged", "Cracked"]),
    ...
]
```

2. Register in `_detect_area_type()`:
```python
if any(x in name for x in ["kitchen", "kit"]):
    return "kitchen"
```

3. Add to `_build_inputs_for_area()`:
```python
elif area_type == "kitchen":
    neg_template = KITCHEN_NEG_INPUTS
    pos_template = KITCHEN_POS_INPUTS
```

### Change thermal severity thresholds

Edit `config/constants.py`:
```python
DELTA_T_HIGH = 7.0       # was 6.0 — raise bar for HIGH
DELTA_T_MODERATE = 4.0   # was 3.0 — raise bar for MODERATE
```

### Add a new report section

1. Generate the section data in `section_generator.py → generate_all_sections()`
2. Pass it through `ddr_assembler.py → assemble_ddr()`
3. Add the Jinja2 block in `ddr_template.html`
4. Add CSS in `style.css` if new visual components are needed

### Re-generate PDF without re-running LLM

After any first full run, `tmp/merged_report.json` exists:
```bash
.venv/bin/python main.py --from-merged tmp/merged_report.json
```

This skips Stages 1–3 entirely (no LLM calls, no PDF parsing) and jumps directly to Section Generation + PDF build. Use this when iterating on template/CSS changes.
