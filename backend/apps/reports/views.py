"""ReportViewSet — owns status transitions + locks finals."""
from __future__ import annotations

import os
import re
import logging
import uuid
import tempfile
from django.core.cache import cache
from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role

from .models import Report, ReportStatus, SharedReportContext
from .permissions import CanReadReport, CanWriteReport
from .serializers import ReportSerializer, SharedReportContextSerializer

logger = logging.getLogger(__name__)

def _is_admin_or_lead(user) -> bool:
    return user.is_superuser or user.role in (Role.ADMIN, Role.LEAD)


class ReportViewSet(viewsets.ModelViewSet):
    """
    GET    /api/reports                        list, scoped by membership
    POST   /api/reports                        any project member
    GET    /api/reports/{id}                   project members only
    PATCH  /api/reports/{id}                   members only; 409 if status='final'
    DELETE /api/reports/{id}                   admin/lead
    """

    serializer_class = ReportSerializer
    permission_classes = (IsAuthenticated, CanReadReport, CanWriteReport)
    http_method_names = ("get", "post", "patch", "delete", "head", "options")

    def get_queryset(self):
        user = self.request.user
        qs = Report.objects.select_related("project", "project__client", "submitter")
        project_id = self.request.query_params.get("project")
        if project_id:
            qs = qs.filter(project_id=project_id)

        if _is_admin_or_lead(user):
            return qs
        return qs.filter(
            Q(project__lead=user) | Q(project__members=user)
        ).distinct()

    def perform_create(self, serializer):
        user = self.request.user
        project = serializer.validated_data["project"]
        if not project.has_member(user):
            raise PermissionDenied("Not a member of the project.")
        serializer.save(submitter=user)

    def update(self, request, *args, **kwargs):
        instance: Report = self.get_object()
        new_status = request.data.get("status")
        user_is_staff = _is_admin_or_lead(request.user)

        # If the report is currently final (locked)
        if instance.is_locked:
            # The only permitted action is status transition to non-final (unlock)
            unlock = new_status and new_status != ReportStatus.FINAL
            if not unlock:
                return Response(
                    {"detail": "Report is final and locked. Transition to a non-final status to edit."},
                    status=status.HTTP_409_CONFLICT,
                )
            # Reopening is allowed but only for admin/lead
            if not user_is_staff:
                return Response(
                    {"detail": "Only admin/lead can reopen a final report."},
                    status=status.HTTP_403_FORBIDDEN,
                )
        else:
            # If the report is not locked, but user is trying to mark it final
            if new_status == ReportStatus.FINAL and not user_is_staff:
                return Response(
                    {"detail": "Only admin/lead can mark a report as final."},
                    status=status.HTTP_403_FORBIDDEN,
                )

        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        if not _is_admin_or_lead(request.user):
            raise PermissionDenied("Only admin/lead can delete reports.")
        instance = self.get_object()
        if instance.is_locked and request.user.role != Role.ADMIN and not request.user.is_superuser:
            raise PermissionDenied("Report is final. Only admin can delete locked reports.")
        return super().destroy(request, *args, **kwargs)



class ReportExportAPIView(APIView):
    """
    Standalone APIView — completely bypasses DRF router to guarantee URL resolution.
    """
    permission_classes = (IsAuthenticated,)

    def post(self, request, report_id):
        from apps.reports.models import Report
        from apps.templates_admin.models import ReportTemplate
        from apps.accounts.models import Role
        import re, os, uuid, tempfile
        import logging
        
        logger = logging.getLogger(__name__)
        
        # 1. Manual DB lookup to prevent silent DRF 404s
        report = Report.objects.filter(pk=report_id).first()
        if not report:
            return Response(
                {"error": f"Report ID {report_id} completely missing from database."}, 
                status=status.HTTP_404_NOT_FOUND
            )

        # 2. Permissions check
        is_staff = request.user.is_superuser or getattr(request.user, 'role', None) in (Role.ADMIN, Role.LEAD)
        if report.submitter != request.user and not is_staff:
            return Response(
                {"detail": "Only the report owner or staff can export."},
                status=status.HTTP_403_FORBIDDEN
            )

        # 3. Format check
        export_format = request.query_params.get("format")
        if export_format not in ("docx", "pdf"):
            return Response(
                {"error": "Only format=docx or format=pdf is currently supported."},
                status=status.HTTP_501_NOT_IMPLEMENTED
            )

        # 4. Template resolution
        template_obj = getattr(report, 'template', None)
        if not template_obj:
            template_obj = ReportTemplate.objects.filter(is_default=True).first()

        if not template_obj or not template_obj.file or not template_obj.file.name:
            return Response(
                {"error": "No export template found in the system. Please upload a default template."},
                status=status.HTTP_400_BAD_REQUEST
            )

        template_path = template_obj.file.path

        # 5. PDF Flow (Celery)
        if export_format == "pdf":
            from apps.render.tasks import render_pdf_task
            from django.core.cache import cache
            
            safe_code = re.sub(r'[\\/*?:"<>| ]', "_", report.report_code)
            filename = f"Report_{safe_code}.pdf"
            
            reports_tmp_dir = os.path.join(tempfile.gettempdir(), "reports")
            os.makedirs(reports_tmp_dir, exist_ok=True)
            output_pdf_path = os.path.join(reports_tmp_dir, f"{report.id}_{uuid.uuid4().hex}.pdf")
            
            task = render_pdf_task.delay(report.id, template_path, output_pdf_path)
            cache.set(f"task_owner_{task.id}", request.user.id, timeout=86400)
            cache.set(f"task_filename_{task.id}", filename, timeout=86400)
            
            return Response(
                {"task_id": task.id, "status_url": f"/api/tasks/{task.id}/"},
                status=status.HTTP_202_ACCEPTED
            )

        # 6. DOCX Flow (Synchronous)
        from apps.render.services import render_docx
        try:
            # WINDOWS FIX: delete=False prevents permission crashes when Django tries to read it
            temp_file = tempfile.NamedTemporaryFile(suffix=".docx", delete=False)
            render_docx(report, template_path, temp_file)
            temp_file.close() # Close the file so Windows releases the lock
            
            safe_code = re.sub(r'[\\/*?:"<>| ]', "_", report.report_code)
            filename = f"Report_{safe_code}.docx"
            
            # Open it in read-binary mode for the FileResponse
            return FileResponse(open(temp_file.name, 'rb'), as_attachment=True, filename=filename)
            
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            logger.error("Failed to render docx", exc_info=True)
            return Response(
                {"error": "An internal error occurred during DOCX rendering."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

class ReportContextViewSet(viewsets.GenericViewSet, viewsets.mixins.RetrieveModelMixin, viewsets.mixins.UpdateModelMixin):
    """
    GET    /api/reports/{report_pk}/context/
    PATCH  /api/reports/{report_pk}/context/
    """
    serializer_class = SharedReportContextSerializer
    permission_classes = (IsAuthenticated, CanReadReport, CanWriteReport)
    http_method_names = ("get", "put", "patch", "head", "options")
    lookup_field = "report_id"

    def get_queryset(self):
        user = self.request.user
        qs = SharedReportContext.objects.select_related("report", "report__project", "report__project__client")
        if _is_admin_or_lead(user):
            return qs
        return qs.filter(
            Q(report__project__lead=user) | Q(report__project__members=user)
        ).distinct()

    def get_object(self):
        # We override get_object to allow fallback creation in case the post_save signal missed it.
        # But we still need to respect permissions which DRF checks inside get_object by calling check_object_permissions.
        queryset = self.filter_queryset(self.get_queryset())
        lookup_url_kwarg = self.lookup_url_kwarg or self.lookup_field
        assert lookup_url_kwarg in self.kwargs, (
            f"Expected view {self.__class__.__name__} to be called with a URL keyword argument "
            f"named '{lookup_url_kwarg}'. Fix your URL conf, or set the `.lookup_field` "
            f"attribute on the view correctly."
        )
        report_id = self.kwargs[lookup_url_kwarg]

        # First, ensure the user has permission to see the report itself.
        try:
            report_qs = Report.objects.all()
            if not _is_admin_or_lead(self.request.user):
                report_qs = report_qs.filter(
                    Q(project__lead=self.request.user) | Q(project__members=self.request.user)
                ).distinct()
            report = report_qs.get(pk=report_id)
        except Report.DoesNotExist:
            from django.http import Http404
            raise Http404("Report not found.")

        # Now get or create the context
        obj, created = SharedReportContext.objects.get_or_create(report=report)

        # May raise a permission denied
        self.check_object_permissions(self.request, report)
        return obj

    def draft(self, request, *args, **kwargs):
        """PUT /api/reports/{id}/context/draft/"""
        try:
            instance = self.get_object()
        except Exception:
            from django.http import Http404
            raise Http404("Report context not found.")

        # Safely extract payload without direct KeyError lookups
        draft_text = request.data.get("key_observations", "") if isinstance(request.data, dict) else ""
        
        instance.draft_key_observations = draft_text
        instance.save(update_fields=["draft_key_observations"])
        
        return Response({"status": "draft saved"}, status=status.HTTP_200_OK)

    def finalize(self, request, *args, **kwargs):
        """PUT /api/reports/{id}/context/finalize/"""
        try:
            instance = self.get_object()
        except Exception:
            from django.http import Http404
            raise Http404("Report context not found.")

        # Pass instance and data, use partial=True for flexibility, and ensure safe save
        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True) # Throws 400 Bad Request, not 500
        serializer.save(draft_key_observations=None)
        
        return Response(serializer.data, status=status.HTTP_200_OK)
