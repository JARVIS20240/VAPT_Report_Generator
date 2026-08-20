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
        os.path.join(os.path.dirname(__file__), "static", "render", "assets", "new_header_Image.png")
    )
    return "file:///" + logo_path.replace("\\", "/")


def _get_footer_file_url() -> str:
    footer_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "static", "render", "assets", "new_footer_Image.png")
    )
    return "file:///" + footer_path.replace("\\", "/")


def _render_pdf_fallback(html: str, output_path: str, include_header: bool = True, include_footer: bool = True) -> None:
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

    # When both header and footer are suppressed (e.g. for clean DOCX conversion input),
    # inject CSS to suppress CSS Paged Media margin-box content so no margin boxes are drawn.
    if not include_header and not include_footer:
        suppression_style = "<style>"
        suppression_style += "@page body { "
        suppression_style += "@top-left { content: none !important; } "
        suppression_style += "@top-center { content: none !important; } "
        suppression_style += "@top-right { content: none !important; } "
        suppression_style += "@bottom-left { content: none !important; } "
        suppression_style += "@bottom-center { content: none !important; } "
        suppression_style += "@bottom-right { content: none !important; } "
        suppression_style += "} "
        suppression_style += "@page cover { @bottom-center { content: none !important; } } "
        suppression_style += "@page backcover { @bottom-center { content: none !important; } } "
        suppression_style += "</style>"
        pdf_html = html + suppression_style
    else:
        pdf_html = html

    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as tf:
        tf.write(pdf_html)
        temp_html_path = tf.name

    try:
        cmd = [
            exe,
            "--headless=new",
            "--disable-gpu",
        ]

        if not include_header and not include_footer:
            cmd.append("--no-pdf-header-footer")
        elif include_header or include_footer:
            if include_header:
                logo_url = _get_logo_file_url()
                header_tmpl = f'<div style="width: 100%; margin: 0 0.4in; display: flex; align-items: flex-end;"><img src="{logo_url}" style="width: 100%; height: auto; object-fit: contain;"></div>'
            else:
                header_tmpl = '<div></div>'

            if include_footer:
                footer_url = _get_footer_file_url()
                footer_tmpl = f'<div style="width: 100%; margin: 0 0.4in; display: flex; align-items: center; justify-content: space-between;"><img src="{footer_url}" style="height: 22px; width: auto; object-fit: contain;"><div style="font-family: \'Calibri\', \'Arial\', sans-serif; font-size: 9pt; color: #333333; font-weight: 500; white-space: nowrap;">Page <span class="pageNumber"></span> of <span class="totalPages"></span></div></div>'
            else:
                footer_tmpl = '<div></div>'

            cmd += [
                "--display-header-footer",
                f"--header-template={header_tmpl}",
                f"--footer-template={footer_tmpl}",
            ]

        cmd += [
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


def render_report_pdf(html: str, output_path: str, include_header: bool = True, include_footer: bool = True) -> str:
    """
    Converts HTML string to PDF via WeasyPrint (or headless fallback if GTK DLLs missing)
    and writes it to output_path.

    Parameters:
        html: Self-contained HTML string from render_report_html() including
              inlined preview.css and base64-encoded images/charts.
        output_path: Absolute filesystem path where the PDF will be written.
        include_header: If False, suppresses header logo/line content while preserving top margin space.
        include_footer: If False, suppresses footer copyright and page-number content.
                        When either include_header or include_footer is False, all six CSS
                        Paged Media margin-box slots are suppressed so pdf2docx receives
                        clean body-only content.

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
        if not include_header or not include_footer:
            suppression_style = "<style>"
            suppression_style += "@page body { "
            suppression_style += "@top-left { content: none !important; } "
            suppression_style += "@top-center { content: none !important; } "
            suppression_style += "@top-right { content: none !important; } "
            suppression_style += "@bottom-left { content: none !important; } "
            suppression_style += "@bottom-center { content: none !important; } "
            suppression_style += "@bottom-right { content: none !important; } "
            suppression_style += "} "
            suppression_style += "@page cover { @bottom-center { content: none !important; } } "
            suppression_style += "@page backcover { @bottom-center { content: none !important; } } "
            suppression_style += "</style>"
            pdf_html = html + suppression_style
        else:
            pdf_html = html
        weasyprint.HTML(string=pdf_html).write_pdf(target=output_path)
    except (OSError, ImportError) as e:
        logger.warning(f"WeasyPrint failed due to missing system C-libraries ({e}), using fallback: {e}")
        _render_pdf_fallback(html, output_path, include_header=include_header, include_footer=include_footer)

    if not os.path.exists(output_path) or os.path.getsize(output_path) == 0:
        raise RuntimeError(f"Failed to produce a non-empty PDF file at {output_path}")

    return output_path
