"""
Audit Log Views (Phase 8, Piece 8.4).
"""
from __future__ import annotations

from datetime import datetime, time

from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.pagination import PageNumberPagination

from apps.accounts.permissions import IsAdmin
from apps.audit.models import AuditLog
from apps.audit.serializers import AuditLogSerializer


class AuditLogPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 100


def _parse_filter_date(date_str: str, field_name: str, is_end: bool = False) -> datetime:
    """Parses ISO-8601 datetime or date string into a timezone-aware datetime."""
    dt = parse_datetime(date_str)
    if dt is not None:
        if timezone.is_naive(dt):
            dt = timezone.make_aware(dt, timezone.get_current_timezone())
        return dt

    d = parse_date(date_str)
    if d is not None:
        target_time = time.max if is_end else time.min
        dt = datetime.combine(d, target_time)
        return timezone.make_aware(dt, timezone.get_current_timezone())

    raise ValidationError(
        {
            field_name: f"Invalid date format '{date_str}'. Expected ISO-8601 format (e.g. YYYY-MM-DD or YYYY-MM-DDTHH:MM:SSZ)."
        }
    )


class AuditLogListView(ListAPIView):
    """
    GET /api/audit
    Admin-only, filterable, paginated audit log listing.

    Query parameters:
      - ?actor=<user_id>
      - ?object_type=<str>
      - ?action=<str>
      - ?date_from=<ISO date>
      - ?date_to=<ISO date>
      - ?page=<int>, ?page_size=<int>
    """

    permission_classes = [IsAdmin]
    serializer_class = AuditLogSerializer
    pagination_class = AuditLogPagination

    # TODO(8.7): confirm (actor, ts) and (object_type, ts) indexes exist for this query's filter patterns.
    def get_queryset(self):
        qs = AuditLog.objects.select_related("actor").order_by("-ts")

        params = self.request.query_params

        actor = params.get("actor")
        if actor:
            if not str(actor).isdigit():
                raise ValidationError({"actor": f"Invalid actor ID '{actor}'. Expected integer."})
            qs = qs.filter(actor_id=int(actor))

        object_type = params.get("object_type")
        if object_type:
            qs = qs.filter(object_type__icontains=object_type.strip())

        action = params.get("action")
        if action:
            qs = qs.filter(action__iexact=action.strip())

        date_from = params.get("date_from")
        if date_from:
            dt_from = _parse_filter_date(date_from, "date_from", is_end=False)
            qs = qs.filter(ts__gte=dt_from)

        date_to = params.get("date_to")
        if date_to:
            dt_to = _parse_filter_date(date_to, "date_to", is_end=True)
            qs = qs.filter(ts__lte=dt_to)

        return qs
