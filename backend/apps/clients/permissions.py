"""Permission classes for clients/projects.

Reference: phase doc §7 — admin/lead can create; analysts only see clients
of projects they're members of.
"""
from __future__ import annotations

from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.accounts.models import Role


def _is_admin(user) -> bool:
    return bool(
        user and user.is_authenticated
        and (user.is_superuser or user.role == Role.ADMIN)
    )


def _is_admin_or_lead(user) -> bool:
    return bool(
        user and user.is_authenticated
        and (user.is_superuser or user.role in (Role.ADMIN, Role.LEAD))
    )


class IsAdminOrLeadForWrite(BasePermission):
    """Read: any authenticated user; write: admin or lead."""

    def has_permission(self, request, view) -> bool:
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return _is_admin_or_lead(request.user)


class IsProjectMember(BasePermission):
    """Object-level: user is admin OR project lead OR in members."""

    def has_object_permission(self, request, view, obj) -> bool:
        # `obj` may be a Project, or a Report (which has .project) — caller
        # passes the right one; here we expect Project.
        return obj.has_member(request.user)
