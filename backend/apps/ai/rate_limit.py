"""Per-user hourly rate limiting utilities for AI Assist features (Phase 9, Piece 9.6)."""
from __future__ import annotations

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone


def get_hourly_rate_limit() -> int:
    """Returns the configured hourly rate limit per user."""
    return getattr(settings, "AI_RATE_LIMIT_PER_HOUR", 20)


def check_and_increment_rate_limit(user, limit: int | None = None) -> tuple[bool, int]:
    """Checks if user has exceeded their hourly AI quota and increments the counter.

    Args:
        user: The authenticated User model instance.
        limit: Optional override for the limit (defaults to settings.AI_RATE_LIMIT_PER_HOUR).

    Returns:
        tuple (allowed: bool, current_count: int)
    """
    if limit is None:
        limit = get_hourly_rate_limit()

    now = timezone.now()
    # Unique cache key per user per hour window (YYYYMMDDHH)
    key = f"ai_rate_limit:{user.id}:{now.strftime('%Y%m%d%H')}"

    try:
        # Atomic add returns True if key was created, False if key already exists
        added = cache.add(key, 1, timeout=3600)
        if added:
            current_count = 1
        else:
            current_count = cache.incr(key)
    except Exception:
        current_count = (cache.get(key) or 0) + 1
        cache.set(key, current_count, timeout=3600)

    if current_count > limit:
        return False, current_count

    return True, current_count


# Backward-compatible alias
check_rate_limit = check_and_increment_rate_limit

