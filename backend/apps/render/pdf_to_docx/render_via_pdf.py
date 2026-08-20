"""
DOCX-via-PDF Renderer.
Orchestrates:  context → HTML → PDF → DOCX → inject Word header/footer

Strategy
--------
1.  Render the HTML to a PDF with blank header/footer margins
    (include_header=False, include_footer=False).  The page margins are
    preserved so body content is positioned identically to the PDF export,
    but no text or image is placed in the margin boxes — giving pdf2docx
    clean body-only input with no leaked footer tables in the output.

2.  Convert the clean PDF to DOCX via pdf2docx.

3.  Inject Word-native header (logo) and footer (copyright + page number)
    into the DOCX so every body page carries the correct chrome.
"""
from __future__ import annotations

import logging
import os
import tempfile
from typing import Any, Dict

from .convert_pdf_to_docx import convert_pdf_to_docx
from .docx_postprocess import inject_word_headers_footers

logger = logging.getLogger(__name__)


def render_report_docx_via_pdf(context: Dict[str, Any], docx_output_path: str) -> str:
    """
    Render a VAPT report as DOCX via: HTML → PDF (blank margins) → DOCX → inject header/footer.

    Args:
        context: Validated report context dict from ``build_context()``.
        docx_output_path: Absolute path for the final ``.docx`` file.

    Returns:
        *docx_output_path* on success.

    Raises:
        ValueError: Context dict is invalid.
        RuntimeError: PDF generation or conversion failed.
    """
    from apps.render.render_html import render_report_html
    from apps.render.render_pdf import render_report_pdf

    if not isinstance(context, dict) or "report" not in context:
        raise ValueError("Invalid context dictionary: missing 'report' key")

    output_dir = os.path.dirname(docx_output_path)
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    html_content = render_report_html(context)

    temp_pdf_fd, temp_pdf_path = tempfile.mkstemp(suffix=".pdf", prefix="report_render_")
    os.close(temp_pdf_fd)

    try:
        # Step 1 — PDF with blank margins: no header/footer content, but margins preserved.
        # This prevents pdf2docx from picking up footer text and placing it as body tables.
        render_report_pdf(html_content, temp_pdf_path, include_header=False, include_footer=False)

        # Step 2 — Convert clean PDF to DOCX.
        convert_pdf_to_docx(temp_pdf_path, docx_output_path)

        # Step 3 — Inject Word-native header (logo) and footer (copyright + page number).
        inject_word_headers_footers(docx_output_path)

    finally:
        if os.path.exists(temp_pdf_path):
            try:
                os.remove(temp_pdf_path)
            except OSError:
                pass

    return docx_output_path

