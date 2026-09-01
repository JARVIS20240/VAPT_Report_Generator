"""Permission classes for AI Assist endpoints."""
from __future__ import annotations

from rest_framework.exceptions import Throttled
from rest_framework.permissions import BasePermission

from .rate_limit import check_and_increment_rate_limit


class HasAIRateLimitQuota(BasePermission):
    """Checks whether the authenticated user has remaining hourly quota for AI calls."""

    def has_permission(self, request, view) -> bool:
        if not request.user or not request.user.is_authenticated:
            return True  # IsAuthenticated handles 401 for anonymous users

        allowed, _ = check_and_increment_rate_limit(request.user)
        if not allowed:
            raise Throttled(detail="AI rate limit exceeded. Try again later.")

        return True
