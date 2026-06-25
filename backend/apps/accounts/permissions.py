"""Role-based DRF permission classes."""
from __future__ import annotations

from rest_framework.permissions import BasePermission

from .models import Role


class IsAdmin(BasePermission):
    """Only role=admin (or Django superuser) passes."""

    def has_permission(self, request, view) -> bool:
        u = request.user
        return bool(u and u.is_authenticated and (u.is_superuser or u.role == Role.ADMIN))


class IsLeadOrAdmin(BasePermission):
    def has_permission(self, request, view) -> bool:
        u = request.user
        return bool(
            u and u.is_authenticated
            and (u.is_superuser or u.role in (Role.ADMIN, Role.LEAD))
        )


class IsAnalystOrAbove(BasePermission):
    """Admin / Lead / Analyst — i.e. anyone who can write."""

    def has_permission(self, request, view) -> bool:
        u = request.user
        return bool(
            u and u.is_authenticated
            and (u.is_superuser or u.role in (Role.ADMIN, Role.LEAD, Role.ANALYST))
        )
