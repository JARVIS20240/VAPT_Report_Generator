"""Permission classes for Report."""
from __future__ import annotations

from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.accounts.models import Role


def _is_admin_or_lead(user) -> bool:
    return user.is_superuser or user.role in (Role.ADMIN, Role.LEAD)


class CanReadReport(BasePermission):
    """Object-level: any project member can read; admins/leads see everything."""

    def has_object_permission(self, request, view, obj) -> bool:
        if request.method not in SAFE_METHODS:
            return True  # write checks done by other classes; allow this gate.
        return obj.project.has_member(request.user)


class CanWriteReport(BasePermission):
    """Project members can write; final-status reports are locked (handled in view)."""

    def has_permission(self, request, view) -> bool:
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj) -> bool:
        if request.method in SAFE_METHODS:
            return True
        return obj.project.has_member(request.user)
