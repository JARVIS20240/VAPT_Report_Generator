"""
DEPRECATED — not used by the live export pipeline as of Chunk 10.

Production DOCX export uses apps/render/pdf_to_docx/render_via_pdf.py
(PDF-to-DOCX conversion) instead of docxtpl template rendering.

This module is retained for its test coverage as a regression guard and
in case the PDF-to-DOCX approach is revisited. Do not wire this into
views.py or tasks.py without updating this docstring.

Original purpose: DOCX Renderer for VAPT Reports using docxtpl.
Consumes the validated context dict from build_context() / validate_context()
and renders an editable Microsoft Word document matching visual tokens.
"""
from __future__ import annotations

import logging
import os
import tempfile
from typing import Dict, Any

import docx
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docxtpl import DocxTemplate, InlineImage

from .charts import generate_severity_chart

logger = logging.getLogger(__name__)

SEVERITY_HEX_COLORS = {
    "CRITICAL": "C00000",
    "HIGH": "FF0000",
    "MEDIUM": "FFC000",
    "MODERATE": "FFC000",
    "LOW": "00B050",
    "INFORMATIONAL": "0070C0",
    "INFO": "0070C0",
}


def _apply_cell_shading(cell, hex_color: str, text_color_rgb: RGBColor | None = None) -> None:
    """Applies OOXML background fill color and optional text RGB color to a table cell."""
    tcPr = cell._tc.get_or_add_tcPr()
    
    # Remove any existing shd elements
    for child in list(tcPr):
        if child.tag.endswith("shd"):
            tcPr.remove(child)

    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tcPr.append(shd)

    if text_color_rgb:
        for p in cell.paragraphs:
            for r in p.runs:
                r.font.color.rgb = text_color_rgb


def _apply_post_render_severity_shading(doc: DocxTemplate) -> None:
    """
    Post-render pass walking all document tables to set OOXML shading
    for severity cells (Critical, High, Medium, Low, Info) per canonical palette.
    """
    target_texts = set(SEVERITY_HEX_COLORS.keys())
    white_rgb = RGBColor(255, 255, 255)

    for table in doc.docx.tables:
        for row in table.rows:
            for cell in row.cells:
                text_clean = cell.text.strip().upper()
                if text_clean in target_texts:
                    hex_fill = SEVERITY_HEX_COLORS[text_clean]
                    _apply_cell_shading(cell, hex_fill, white_rgb)


def render_report_docx(context: dict, template_path: str, output_path: str) -> str:
    """
    Renders a VAPT report DOCX file from the provided context dictionary
    and docxtpl template file.

    Args:
        context: Context dictionary containing 'report' key conforming to context_schema.json.
        template_path: Absolute path to the .docx template file.
        output_path: Absolute path where the rendered .docx file will be saved.

    Returns:
        output_path on clean completion.
    """
    if not isinstance(context, dict) or "report" not in context:
        raise ValueError("Invalid context dictionary: missing 'report' key")

    if not os.path.exists(template_path):
        raise FileNotFoundError(f"DOCX template file not found at '{template_path}'")

    output_dir = os.path.dirname(output_path)
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    doc = DocxTemplate(template_path)

    # Flatten context dictionary for docxtpl template variable access
    report_data = context.get("report", {})
    pts = report_data.get("penetration_tests", [])

    render_context: Dict[str, Any] = dict(report_data)
    render_context["context"] = context
    render_context["report"] = report_data
    render_context["pt"] = pts[0] if pts else {}

    temp_chart_path = None
    try:
        # 1. Generate severity chart inline image
        pts = report_data.get("penetration_tests", [])
        severity_counts = pts[0].get("severity_counts", {}) if pts else {}
        chart_png_bytes = generate_severity_chart(severity_counts)

        with tempfile.NamedTemporaryFile("wb", suffix=".png", delete=False) as tf:
            tf.write(chart_png_bytes)
            temp_chart_path = tf.name

        render_context["severity_chart"] = InlineImage(
            doc, temp_chart_path, width=Inches(5.5)
        )

        # 2. Process finding screenshots inline images
        for pt in pts:
            for finding in pt.get("findings", []):
                screenshots = finding.get("screenshots", [])
                images_list = []
                for ss in screenshots:
                    file_path = ss.get("file_path")
                    target_disk_path = None

                    if file_path and os.path.exists(file_path) and os.path.isfile(file_path):
                        target_disk_path = file_path

                    if target_disk_path:
                        try:
                            inline_img = InlineImage(
                                doc, target_disk_path, width=Inches(5.5)
                            )
                            ss["_inline_image"] = inline_img
                        except Exception as e:
                            logger.warning(f"Failed to create InlineImage for {target_disk_path}: {e}")
                            ss["_inline_image"] = ""
                    else:
                        ss["_inline_image"] = ""

                    images_list.append({
                        "image": ss["_inline_image"],
                        "caption": ss.get("caption", ""),
                        "_inline_image": ss["_inline_image"],
                    })
                finding["images"] = images_list

        # 3. Render docxtpl template
        doc.render(render_context)

        # 4. Post-render OOXML cell shading for severity cells
        _apply_post_render_severity_shading(doc)

        # 5. Save output DOCX
        doc.save(output_path)

    finally:
        if temp_chart_path and os.path.exists(temp_chart_path):
            try:
                os.remove(temp_chart_path)
            except OSError:
                pass

    if not os.path.exists(output_path) or os.path.getsize(output_path) == 0:
        raise RuntimeError(f"Failed to produce a non-empty DOCX file at {output_path}")

    return output_path
