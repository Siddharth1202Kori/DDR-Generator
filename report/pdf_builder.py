"""
report/pdf_builder.py — HTML/CSS to PDF builder with WeasyPrint.

Features:
- Jinja2 templating for pixel-perfect HTML/CSS layout.
- WeasyPrint conversion to PDF.
- Strict image deduplication using perceptual hashing for real images.
"""

from pathlib import Path
from PIL import Image
import imagehash
from jinja2 import Environment, FileSystemLoader
from weasyprint import HTML

from utils.logger import get_logger
from utils.file_utils import generate_output_filename

logger = get_logger(__name__)


def resolve_image_path(image_key: str, image_map: dict) -> str:
    """Resolve a placeholder key (e.g. '[PHOTO_1]' or 'PHOTO_1') to an absolute file:// path."""
    clean_key = image_key.strip('[]')
    path = image_map.get(clean_key)
    if path and Path(path).exists():
        return Path(path).resolve().as_posix()
    return ""


def build_pdf(ddr_content: dict, image_map: dict, output_dir: str) -> str:
    """Build the final DDR PDF using HTML templates and WeasyPrint."""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    filename = generate_output_filename("DDR_Aligned", "pdf")
    pdf_path = output_path / filename

    s4 = ddr_content.get("section_4", {})

    # 1. Resolve thermal_refs image paths (new structure)
    for ref in s4.get("thermal_refs", []):
        for img_pair in ref.get("images", []):
            # Paths already absolute from section_generator; validate existence
            for key in ("visual_path", "ir_path"):
                p = img_pair.get(key, "")
                if p and not Path(p).exists():
                    img_pair[key] = ""

    # 2. Resolve visual_refs image paths (new structure)
    for ref in s4.get("visual_refs", []):
        valid_paths = []
        for p in ref.get("image_paths", []):
            if p and Path(p).exists():
                valid_paths.append(p)
        ref["image_paths"] = valid_paths

    # 3. Legacy thermal_images (kept for backward compat)
    for t in s4.get("thermal_images", []):
        t["ir_path"] = resolve_image_path(t.get("ir_placeholder", ""), image_map)
        t["visual_path"] = resolve_image_path(t.get("visual_placeholder", ""), image_map)

    # 4. Legacy real_images deduplication
    unique_real = []
    seen_hashes = set()
    for r in s4.get("real_images", []):
        img_path_str = resolve_image_path(r.get("placeholder", ""), image_map)
        if not img_path_str:
            continue
        try:
            with Image.open(img_path_str) as img:
                h = imagehash.average_hash(img)
            if h in seen_hashes:
                continue
            seen_hashes.add(h)
        except Exception:
            pass
        r["path"] = img_path_str
        unique_real.append(r)
    s4["real_images"] = unique_real

    # 5. Jinja2 Templating
    template_dir = Path(__file__).parent / "templates"
    env = Environment(loader=FileSystemLoader(str(template_dir)))
    template = env.get_template("ddr_template.html")

    html_out = template.render(ddr=ddr_content)

    # 6. WeasyPrint Generation
    HTML(string=html_out, base_url=str(template_dir)).write_pdf(str(pdf_path))

    logger.info(f"WeasyPrint PDF generated: {pdf_path}")
    return str(pdf_path)
