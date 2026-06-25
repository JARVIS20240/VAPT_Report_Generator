"""ClientViewSet, ProjectViewSet."""
from __future__ import annotations

from django.db.models import Count, Q
from rest_framework import status, viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import Role

from .models import Client, Project
from .permissions import IsAdminOrLeadForWrite, IsProjectMember
from .serializers import ClientSerializer, ProjectSerializer


def _is_admin_or_lead(user) -> bool:
    return user.is_superuser or user.role in (Role.ADMIN, Role.LEAD)


class ClientViewSet(viewsets.ModelViewSet):
    """
    GET    /api/clients
    POST   /api/clients          (admin/lead)
    GET    /api/clients/{id}
    PATCH  /api/clients/{id}
    DELETE /api/clients/{id}     (admin/lead)
    """

    serializer_class = ClientSerializer
    permission_classes = (IsAuthenticated, IsAdminOrLeadForWrite)
    http_method_names = ("get", "post", "patch", "delete", "head", "options")

    def get_queryset(self):
        user = self.request.user
        qs = Client.objects.annotate(project_count=Count("projects"))
        if _is_admin_or_lead(user):
            return qs
        # Analyst / viewer: only clients with at least one project they're a member of.
        return qs.filter(
            Q(projects__lead=user) | Q(projects__members=user)
        ).distinct()


class ProjectViewSet(viewsets.ModelViewSet):
    """
    GET    /api/projects               list (scoped by membership for non-leads)
    POST   /api/projects               admin/lead only
    GET    /api/projects/{id}          must be a project member (or admin/lead)
    PATCH  /api/projects/{id}          admin/lead only
    DELETE /api/projects/{id}          admin/lead only
    """

    serializer_class = ProjectSerializer
    permission_classes = (IsAuthenticated, IsAdminOrLeadForWrite)
    http_method_names = ("get", "post", "patch", "delete", "head", "options")

    def get_queryset(self):
        user = self.request.user
        qs = Project.objects.select_related("client", "lead").prefetch_related("members")
        client_id = self.request.query_params.get("client")
        if client_id:
            qs = qs.filter(client_id=client_id)

        if _is_admin_or_lead(user):
            return qs
        return qs.filter(Q(lead=user) | Q(members=user)).distinct()

    def perform_create(self, serializer):
        user = self.request.user
        lead = serializer.validated_data.get("lead")
        # Per phase doc §7: lead must be admin or be the assigned `lead`.
        if not (user.is_superuser or user.role == Role.ADMIN) and lead != user:
            raise PermissionDenied("Leads can only create projects where they are the lead.")
        serializer.save()

    def retrieve(self, request, *args, **kwargs):
        project = self.get_object()
        if not project.has_member(request.user):
            raise PermissionDenied("Not a member of this project.")
        return Response(self.get_serializer(project).data)
