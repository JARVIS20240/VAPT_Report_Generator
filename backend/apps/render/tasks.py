"""
Celery background tasks for report rendering.

All tasks delegate to services.py for the actual pipeline logic.
"""
from __future__ import annotations

import logging
import os
from uuid import uuid4

from celery import shared_task
from django.conf import settings

from apps.reports.models import Report

from .services import export_docx, export_pdf

logger = logging.getLogger(__name__)


@shared_task(bind=True)
def render_pdf_task(self, report_id: int) -> dict:
    """
    Celery task to export a report as PDF via services.export_pdf().

    Args:
        report_id: Database primary key of the Report.

    Returns:
        dict: {"status": "success", "file_path": output_path}
    """
    report = Report.objects.get(pk=report_id)

    media_root = getattr(settings, "MEDIA_ROOT", "media")
    reports_dir = os.path.join(media_root, "generated_reports")
    os.makedirs(reports_dir, exist_ok=True)

    task_id_str = str(self.request.id) if getattr(self, "request", None) and getattr(self.request, "id", None) else uuid4().hex[:8]
    filename = f"report_{report_id}_{task_id_str}.pdf"
    output_path = os.path.abspath(os.path.join(reports_dir, filename))

    export_pdf(report, output_path)

    return {
        "status": "success",
        "file_path": output_path,
    }


@shared_task(bind=True)
def render_docx_task(self, report_id: int) -> dict:
    """
    Celery task to export a report as DOCX via services.export_docx().

    Args:
        report_id: Database primary key of the Report.

    Returns:
        dict: {"status": "success", "file_path": output_path}
    """
    report = Report.objects.get(pk=report_id)

    media_root = getattr(settings, "MEDIA_ROOT", "media")
    reports_dir = os.path.join(media_root, "generated_reports")
    os.makedirs(reports_dir, exist_ok=True)

    task_id_str = str(self.request.id) if getattr(self, "request", None) and getattr(self.request, "id", None) else uuid4().hex[:8]
    filename = f"report_{report_id}_{task_id_str}.docx"
    output_path = os.path.abspath(os.path.join(reports_dir, filename))

    export_docx(report, output_path)

    return {
        "status": "success",
        "file_path": output_path,
    }
