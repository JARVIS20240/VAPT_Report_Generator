"""ReportViewSet — owns status transitions + locks finals."""
from __future__ import annotations

from django.db.models import Q
from rest_framework import status, viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import Role

from .models import Report, ReportStatus, SharedReportContext
from .permissions import CanReadReport, CanWriteReport
from .serializers import ReportSerializer, SharedReportContextSerializer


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
