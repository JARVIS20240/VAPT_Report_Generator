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
