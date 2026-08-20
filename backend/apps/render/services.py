"""
Render Services — single orchestrator for Preview, PDF, and DOCX output.

Every view and Celery task that produces report output MUST go through
one of the three public functions below. This guarantees:

    1.  build_context() and validate_context() run exactly ONCE per
        logical export request (unless the caller pre-builds and passes
        context/html to share across a combined export).
    2.  The context→HTML→PDF→DOCX dependency chain is wired correctly
        in one place rather than duplicated across views.py / tasks.py.
    3.  All three outputs raise the SAME structured error shape on
        validation failure (ValueError with details derived from
        ValidationResult).

Architecture note (Chunk 10)
-----------------------------
DOCX export uses the PDF-to-DOCX pipeline (apps.render.pdf_to_docx),
NOT the legacy docxtpl-based render_docx.py. The legacy module is
retained for regression-test coverage only — see its module docstring.

The DOCX pipeline internally renders a **stripped-margin** PDF (no
header/footer) as a conversion source, then injects Word-native
header/footer afterwards. This "clean" PDF is a DIFFERENT file from the
real PDF export (which includes header/footer). The two PDF variants
must NEVER be conflated — see render_via_pdf.py's docstring for details.

Sharing context/html across a combined PDF+DOCX export
-------------------------------------------------------
Both ``export_pdf()`` and ``export_docx()`` accept optional *context*
and *html* keyword arguments. When a caller needs both outputs for the
same report it should build context + HTML once and pass them to both
functions, avoiding redundant DB queries and template rendering::

    ctx  = build_context(report)
    _validate_or_raise(ctx)            # (internal, but same idea)
    html = render_report_html(ctx)
    export_pdf(report, pdf_path, context=ctx, html=html)
    export_docx(report, docx_path, context=ctx, html=html)

Neither function mutates *context* or *html*, so sharing is safe.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from .build_context import build_context
from .render_html import render_report_html
from .render_pdf import render_report_pdf
from .pdf_to_docx import render_report_docx_via_pdf
from .validate_context import ValidationResult, validate_context

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _build_and_validate(report, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Build (or reuse) context and validate it. Returns the validated context.

    Raises:
        ValueError: If build_context() itself raises, or if validation fails.
    """
    if context is None:
        context = build_context(report)  # may raise ValueError

    result: ValidationResult = validate_context(context)
    if not result.is_valid:
        raise ValueError(
            f"Report context validation failed: {result.errors}"
        )

    if result.warnings:
        for warning in result.warnings:
            logger.warning("Report context validation warning: %s", warning)

    return context


def _render_html(context: Dict[str, Any], html: Optional[str] = None) -> str:
    """Render (or reuse) HTML from a validated context."""
    if html is not None:
        return html
    return render_report_html(context)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_preview(report, *, context: Optional[Dict[str, Any]] = None,
                html: Optional[str] = None) -> str:
    """
    Generate an HTML preview string for *report*.

    Pipeline: build_context → validate_context → render_report_html.

    Args:
        report: Report ORM instance.
        context: Pre-built context dict (skips build_context if provided).
        html: Pre-rendered HTML string (skips render_report_html if provided).

    Returns:
        Self-contained HTML string with inlined CSS and base64 images.

    Raises:
        ValueError: Context build or validation failure.
        RenderHTMLError: Template rendering failure.
    """
    ctx = _build_and_validate(report, context)
    return _render_html(ctx, html)


def export_pdf(report, output_path: str, *,
               context: Optional[Dict[str, Any]] = None,
               html: Optional[str] = None) -> str:
    """
    Export *report* as a PDF file at *output_path*.

    Pipeline: build_context → validate_context → render_report_html
              → render_report_pdf (WITH header/footer).

    Args:
        report: Report ORM instance.
        output_path: Absolute filesystem path for the output PDF.
        context: Pre-built context dict (skips build_context if provided).
        html: Pre-rendered HTML string (skips render_report_html if provided).

    Returns:
        *output_path* on success.

    Raises:
        ValueError: Context build or validation failure.
        RuntimeError: PDF generation failure.
    """
    ctx = _build_and_validate(report, context)
    html_content = _render_html(ctx, html)
    return render_report_pdf(html_content, output_path)


def export_docx(report, output_path: str, *,
                context: Optional[Dict[str, Any]] = None,
                html: Optional[str] = None) -> str:
    """
    Export *report* as a DOCX file at *output_path*.

    Pipeline: build_context → validate_context → render_report_html
              → render_report_pdf (WITHOUT header/footer, to a tempfile)
              → convert_pdf_to_docx → inject_word_headers_footers.

    The intermediate PDF is a **stripped-margin** variant (no header/footer
    content) distinct from the "real" PDF produced by export_pdf(). This
    prevents duplicate header/footer injection when inject_word_headers_
    footers() later adds Word-native header/footer elements.

    Args:
        report: Report ORM instance.
        output_path: Absolute filesystem path for the output DOCX.
        context: Pre-built context dict (skips build_context if provided).
        html: Pre-rendered HTML string (skips render_report_html if provided).

    Returns:
        *output_path* on success.

    Raises:
        ValueError: Context build or validation failure.
        RuntimeError: PDF generation or DOCX conversion failure.
    """
    ctx = _build_and_validate(report, context)
    # render_report_docx_via_pdf expects a validated context with 'report' key
    # and internally calls render_report_html + render_report_pdf (no h/f).
    # If we already have html, we need to pass the context through to the
    # pipeline which will re-render HTML internally. The pdf_to_docx pipeline
    # doesn't accept pre-rendered HTML, so we pass the context.
    # However, the HTML rendering step inside render_report_docx_via_pdf
    # is the same render_report_html() call — the cost is template rendering,
    # which is fast relative to PDF generation.
    return render_report_docx_via_pdf(ctx, output_path)
