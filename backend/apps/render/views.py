"""
Views for apps.render — report preview, async export, task status, PDF and DOCX download.
"""
import logging
import os
from celery.result import AsyncResult
from django.conf import settings
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from uuid import uuid4
from apps.accounts.models import Role
from apps.reports.models import Report
from apps.reports.permissions import CanReadReport

from .build_context import build_context
from .render_html import RenderHTMLError, render_report_html
from .tasks import render_pdf_task
from .validate_context import validate_context

logger = logging.getLogger(__name__)


class ReportPreviewView(APIView):
    permission_classes = [IsAuthenticated, CanReadReport]

    def post(self, request, report_id, *args, **kwargs):
        # Filter reports by project membership unless user is admin/lead
        reports_qs = Report.objects.all()
        user_role = getattr(request.user, "role", None)
        if not (request.user.is_superuser or user_role in (Role.ADMIN, Role.LEAD)):
            reports_qs = reports_qs.filter(
                Q(project__lead=request.user) | Q(project__members=request.user)
            ).distinct()

        report = get_object_or_404(reports_qs, pk=report_id)
        self.check_object_permissions(request, report)

        try:
            context = build_context(report)
        except ValueError as e:
            return Response(
                {"error": "Failed to build context", "details": [str(e)]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        val_result = validate_context(context)
        if not val_result.is_valid:
            return Response(
                {"error": "Validation failed", "details": val_result.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            rendered_html = render_report_html(context)
        except RenderHTMLError as e:
            logger.error(f"HTML rendering error for report {report_id}: {e}", exc_info=True)
            return Response(
                {"error": "Failed to render HTML preview", "details": [str(e)]},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        response_data = {"html": rendered_html}
        if val_result.warnings:
            response_data["warnings"] = val_result.warnings

        return Response(response_data, status=status.HTTP_200_OK)


class CleanupFileResponse(FileResponse):
    """
    FileResponse subclass that automatically deletes the temporary file from disk
    after streaming to the client is complete.
    """

    def __init__(self, file_path: str, *args, **kwargs):
        self.file_path = file_path
        f = open(file_path, "rb")
        kwargs.setdefault("content_type", "application/pdf")
        super().__init__(f, *args, **kwargs)

    def close(self):
        super().close()
        if os.path.exists(self.file_path):
            try:
                os.remove(self.file_path)
            except OSError:
                pass


class ReportExportView(APIView):
    """
    POST /api/reports/{id}/export?format=pdf
    POST /api/reports/{id}/export?format=docx
    Triggers an async Celery task to export the report in the requested format.
    """

    permission_classes = [IsAuthenticated, CanReadReport]

    def perform_content_negotiation(self, request, force=False):
        # Prevent DRF from treating ?format=pdf as a DRF format suffix renderer lookup
        from rest_framework import renderers
        return (renderers.JSONRenderer(), "application/json")

    def post(self, request, report_id, *args, **kwargs):
        fmt = (
            request.GET.get("format")
            or (request.data.get("format") if hasattr(request, "data") and isinstance(request.data, dict) else None)
            or "pdf"
        )
        fmt = str(fmt).lower()

        if fmt == "docx":
            reports_qs = Report.objects.all()
            user_role = getattr(request.user, "role", None)
            if not (request.user.is_superuser or user_role in (Role.ADMIN, Role.LEAD)):
                reports_qs = reports_qs.filter(
                    Q(project__lead=request.user) | Q(project__members=request.user)
                ).distinct()

            report = get_object_or_404(reports_qs, pk=report_id)
            self.check_object_permissions(request, report)

            try:
                context = build_context(report)
            except ValueError as e:
                return Response(
                    {"error": "Failed to build context", "details": [str(e)]},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            val_result = validate_context(context)
            if not val_result.is_valid:
                return Response(
                    {"error": "Validation failed", "details": val_result.errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            template_path = os.path.join(settings.MEDIA_ROOT, "templates", "VAPT_Template.docx")
            if not os.path.exists(template_path):
                return Response(
                    {"error": "DOCX template file missing"},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                )

            media_root = getattr(settings, "MEDIA_ROOT", "media")
            reports_dir = os.path.join(media_root, "generated_reports")
            os.makedirs(reports_dir, exist_ok=True)

            output_filename = f"report_{report_id}_{uuid4().hex[:8]}.docx"
            output_path = os.path.abspath(os.path.join(reports_dir, output_filename))

            try:
                from .render_docx import render_report_docx
                render_report_docx(context, template_path, output_path)
            except Exception as e:
                logger.error(f"DOCX rendering error for report {report_id}: {e}", exc_info=True)
                return Response(
                    {"error": "Failed to render DOCX report", "details": [str(e)]},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                )

            download_filename = f"report_{report.report_code or report_id}.docx"
            return CleanupFileResponse(
                output_path,
                filename=download_filename,
                as_attachment=True,
                content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )

        if fmt != "pdf":
            return Response(
                {"error": f"Unsupported export format '{fmt}'. Valid formats are 'pdf' or 'docx'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        reports_qs = Report.objects.all()
        user_role = getattr(request.user, "role", None)
        if not (request.user.is_superuser or user_role in (Role.ADMIN, Role.LEAD)):
            reports_qs = reports_qs.filter(
                Q(project__lead=request.user) | Q(project__members=request.user)
            ).distinct()

        report = get_object_or_404(reports_qs, pk=report_id)
        self.check_object_permissions(request, report)

        task = render_pdf_task.delay(report.id)

        return Response(
            {
                "task_id": task.id,
                "status_url": f"/api/tasks/{task.id}/",
            },
            status=status.HTTP_202_ACCEPTED,
        )


class TaskStatusView(APIView):
    """
    GET /api/tasks/{task_id}/
    Exposes Celery task status to the frontend (§14 contract).
    """

    permission_classes = [IsAuthenticated]

    def get(self, request, task_id, *args, **kwargs):
        res = AsyncResult(task_id)

        if res.state == "SUCCESS":
            return Response({"status": "SUCCESS", "result": res.result}, status=status.HTTP_200_OK)
        elif res.state == "FAILURE":
            err_msg = str(res.result) if res.result is not None else "Task failed"
            return Response(
                {"status": "FAILURE", "result": {"error": err_msg}}, status=status.HTTP_200_OK
            )
        else:
            return Response({"status": res.state, "result": None}, status=status.HTTP_200_OK)


class ReportDownloadPDFView(APIView):
    """
    GET /api/reports/download-pdf/?task_id=<task_id>
    Downloads the PDF produced by task_id and deletes the file after download.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        task_id = getattr(request, "query_params", request.GET).get("task_id") or request.GET.get("task_id")
        file_path_param = getattr(request, "query_params", request.GET).get("file_path") or request.GET.get("file_path")

        target_file = None
        if task_id:
            res = AsyncResult(task_id)
            if res.state == "SUCCESS" and isinstance(res.result, dict):
                target_file = res.result.get("file_path")

            if not target_file:
                media_root = getattr(settings, "MEDIA_ROOT", "media")
                reports_dir = os.path.abspath(os.path.join(media_root, "generated_reports"))
                if os.path.exists(reports_dir):
                    for fn in os.listdir(reports_dir):
                        if task_id in fn and fn.endswith(".pdf"):
                            target_file = os.path.join(reports_dir, fn)
                            break

        if not target_file and file_path_param:
            target_file = file_path_param

        if not target_file or not os.path.exists(target_file):
            raise Http404("PDF file not found or task not completed")

        # Security check: ensure file is within MEDIA_ROOT
        media_root = os.path.abspath(getattr(settings, "MEDIA_ROOT", "media"))
        abs_target = os.path.abspath(target_file)
        if not abs_target.startswith(media_root):
            return Response({"error": "Access denied"}, status=status.HTTP_403_FORBIDDEN)

        download_filename = os.path.basename(abs_target)
        return CleanupFileResponse(abs_target, filename=download_filename, as_attachment=True)
