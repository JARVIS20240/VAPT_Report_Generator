"""ReportViewSet — owns status transitions + locks finals."""
from __future__ import annotations

from django.db.models import Q
from rest_framework import status, viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import Role

from .models import Report, ReportStatus
from .permissions import CanReadReport, CanWriteReport
from .serializers import ReportSerializer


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
