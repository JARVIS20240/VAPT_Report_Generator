"""
Celery background tasks for report rendering.
"""
from __future__ import annotations

import logging
import os
from uuid import uuid4

from celery import shared_task
from django.conf import settings

from apps.reports.models import Report

from .build_context import build_context
from .render_html import render_report_html
from .render_pdf import render_report_pdf
from .validate_context import validate_context

logger = logging.getLogger(__name__)


@shared_task(bind=True)
def render_pdf_task(self, report_id: int) -> dict:
    """
    Celery task to build context, validate, render HTML, and export PDF for a report.

    Args:
        report_id: Database primary key of the Report.

    Returns:
        dict: {"status": "success", "file_path": output_path}
    """
    report = Report.objects.get(pk=report_id)
    context = build_context(report)

    val_result = validate_context(context)
    if not val_result.is_valid:
        raise ValueError(
            f"Report context validation failed for report_id={report_id}: {val_result.errors}"
        )

    html = render_report_html(context)

    media_root = getattr(settings, "MEDIA_ROOT", "media")
    reports_dir = os.path.join(media_root, "generated_reports")
    os.makedirs(reports_dir, exist_ok=True)

    task_id_str = str(self.request.id) if getattr(self, "request", None) and getattr(self.request, "id", None) else uuid.uuid4().hex[:8]
    filename = f"report_{report_id}_{task_id_str}.pdf"
    output_path = os.path.abspath(os.path.join(reports_dir, filename))

    render_report_pdf(html, output_path)

    return {
        "status": "success",
        "file_path": output_path,
    }
