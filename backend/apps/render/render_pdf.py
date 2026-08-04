"""
WeasyPrint PDF Renderer for VAPT Reports with headless browser fallback for Windows dev hosts.
Consumes the HTML string produced by render_html.py's render_report_html()
and converts it directly to a PDF file.
"""
from __future__ import annotations

import logging
import os
import subprocess
import tempfile

logger = logging.getLogger(__name__)


import base64


def _get_logo_file_url() -> str:
    logo_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "static", "render", "assets", "header.png")
    )
    return "file:///" + logo_path.replace("\\", "/")


def _render_pdf_fallback(html: str, output_path: str) -> None:
    """
    Fallback PDF renderer using headless Edge/Chrome when WeasyPrint's
    GTK C-libraries (gobject/pango) are missing from the host OS (e.g. Windows dev).
    """
    edge_path = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    chrome_path = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

    exe = None
    if os.path.exists(edge_path):
        exe = edge_path
    elif os.path.exists(chrome_path):
        exe = chrome_path

    if not exe:
        raise RuntimeError(
            "WeasyPrint GTK libraries are missing and no headless Edge/Chrome binary was found."
        )

    logo_url = _get_logo_file_url()
    header_tmpl = f'<div style="width: 100%; border-bottom: 1px solid #000000; padding-bottom: 4px; margin: 0 0.4in; display: flex; align-items: flex-end; justify-content: space-between;"><img src="{logo_url}" style="height: 1.1cm; max-height: 1.1cm; object-fit: contain;"></div>'
    footer_tmpl = '<div style="width: 100%; border-top: 1px solid #000000; padding-top: 4px; margin: 0 0.4in; display: flex; align-items: center; justify-content: space-between; font-family: \'Calibri\', \'Arial\', sans-serif; color: #333333;"><div style="width: 15%;"></div><div style="width: 70%; text-align: center; line-height: 1.25; font-size: 12pt; color: #000000;">Cybersecurity Umbrella Corp &copy; 2026,<br>Copying without permission is prohibited. All rights reserved.</div><div style="width: 15%; text-align: right; font-size: 10pt; color: #000000;">Page <span class="pageNumber"></span> of <span class="totalPages"></span></div></div>'

    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as tf:
        tf.write(html)
        temp_html_path = tf.name

    try:
        cmd = [
            exe,
            "--headless=new",
            "--disable-gpu",
            "--display-header-footer",
            f"--header-template={header_tmpl}",
            f"--footer-template={footer_tmpl}",
            "--run-all-compositor-stages-before-draw",
            f"--print-to-pdf={output_path}",
            temp_html_path,
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if res.returncode != 0:
            cmd[1] = "--headless"
            subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    finally:
        if os.path.exists(temp_html_path):
            try:
                os.remove(temp_html_path)
            except OSError:
                pass


def render_report_pdf(html: str, output_path: str) -> str:
    """
    Converts HTML string to PDF via WeasyPrint (or headless fallback if GTK DLLs missing)
    and writes it to output_path.

    Parameters:
        html: Self-contained HTML string from render_report_html() including
              inlined preview.css and base64-encoded images/charts.
        output_path: Absolute filesystem path where the PDF will be written.

    Returns:
        output_path after confirming the file exists and is non-empty.

    Raises:
        ValueError: If html string is empty.
        RuntimeError: If output file is missing or 0 bytes after conversion.
    """
    if not html or not html.strip():
        raise ValueError("HTML content cannot be empty for PDF rendering")

    output_dir = os.path.dirname(output_path)
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    try:
        import weasyprint
        weasyprint.HTML(string=html).write_pdf(target=output_path)
    except (OSError, ImportError) as e:
        logger.warning(f"WeasyPrint failed due to missing system C-libraries ({e}), using fallback: {e}")
        _render_pdf_fallback(html, output_path)

    if not os.path.exists(output_path) or os.path.getsize(output_path) == 0:
        raise RuntimeError(f"Failed to produce a non-empty PDF file at {output_path}")

    return output_path
