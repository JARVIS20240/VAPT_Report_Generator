import re
import tempfile
import logging
import os
from django.http import FileResponse
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.template.loader import render_to_string
from django.shortcuts import get_object_or_404
from apps.accounts.models import Role
from apps.reports.models import Report
from apps.reports.permissions import CanReadReport
from apps.templates_admin.models import ReportTemplate
from .services import build_context, render_docx

logger = logging.getLogger(__name__)

class ReportPreviewView(APIView):
    permission_classes = [IsAuthenticated, CanReadReport]

    def post(self, request, report_id, *args, **kwargs):
        report = get_object_or_404(Report, pk=report_id)
        self.check_object_permissions(request, report)
        
        context = build_context(report)
        html = render_to_string("report_preview.html", {"report": context})
        return Response({"html": html})

import uuid
from django.core.cache import cache
from celery.result import AsyncResult
from .tasks import render_pdf_task

class ReportExportView(APIView):
    permission_classes = [IsAuthenticated, CanReadReport]

    def post(self, request, report_id, *args, **kwargs):
        report = get_object_or_404(Report, pk=report_id)
        self.check_object_permissions(request, report)
        
        is_staff = request.user.is_superuser or request.user.role in (Role.ADMIN, Role.LEAD)
        if report.submitter != request.user and not is_staff:
            return Response({"detail": "Only the report owner or staff can export."}, status=status.HTTP_403_FORBIDDEN)

        export_format = request.query_params.get("format")
        if export_format not in ("docx", "pdf"):
            return Response({"error": "Only format=docx or format=pdf is currently supported."}, status=status.HTTP_501_NOT_IMPLEMENTED)
        
        template_obj = report.template
        if not template_obj:
            template_obj = ReportTemplate.objects.filter(is_default=True).first()
            
        if not template_obj or not template_obj.file or not template_obj.file.name:
            return Response({"error": "No valid template assigned and no default template file available."}, status=status.HTTP_400_BAD_REQUEST)
            
        template_path = template_obj.file.path
        
        if export_format == "pdf":
            safe_code = re.sub(r'[\\/*?:"<>| ]', "_", report.report_code)
            filename = f"Report_{safe_code}.pdf"
            
            reports_tmp_dir = os.path.join(tempfile.gettempdir(), "reports")
            os.makedirs(reports_tmp_dir, exist_ok=True)
            output_pdf_path = os.path.join(reports_tmp_dir, f"{report.id}_{uuid.uuid4().hex}.pdf")
            
            task = render_pdf_task.delay(report.id, template_path, output_pdf_path)
            
            # Map task to user (24 hour TTL) and store filename to return later
            cache.set(f"task_owner_{task.id}", request.user.id, timeout=86400)
            cache.set(f"task_filename_{task.id}", filename, timeout=86400)
            
            return Response({
                "task_id": task.id, 
                "status_url": f"/api/tasks/{task.id}/"
            }, status=status.HTTP_202_ACCEPTED)

        # DOCX flow
        try:
            temp_file = tempfile.NamedTemporaryFile(suffix='.docx', delete=True)
            render_docx(report, template_path, temp_file)
            temp_file.seek(0)
            
            safe_code = re.sub(r'[\\/*?:"<>| ]', "_", report.report_code)
            filename = f"Report_{safe_code}.docx"
            
            return FileResponse(temp_file, as_attachment=True, filename=filename)
            
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            logger.error("Failed to render docx", exc_info=True)
            return Response({"error": "An internal error occurred during DOCX rendering."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class TaskStatusView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, task_id, *args, **kwargs):
        owner_id = cache.get(f"task_owner_{task_id}")
        if not owner_id or owner_id != request.user.id:
            return Response({"detail": "Not authorized to view this task."}, status=status.HTTP_403_FORBIDDEN)
            
        task = AsyncResult(task_id)
        response_data = {
            "status": task.status,
            "result": None
        }
        
        if task.status == 'SUCCESS':
            filename = cache.get(f"task_filename_{task_id}", "Report.pdf")
            response_data["result"] = {
                "download_url": f"/api/reports/download-pdf/?task_id={task_id}",
                "filename": filename
            }
            
        return Response(response_data)
