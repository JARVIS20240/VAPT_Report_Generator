"""
Dashboard Pure Aggregation Services (Phase 8, Piece 8.1).

Pure Python functions that query the ORM and return plain dicts / lists / querysets.
No HTTP / view logic lives here.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.contrib.auth import get_user_model
from django.db.models import Q, QuerySet
from django.utils import timezone

from apps.accounts.models import Role
from apps.clients.models import Project
from apps.findings.models import Finding
from apps.reports.models import Report, ReportStatus

User = get_user_model()


def _is_admin_or_lead(user: Any) -> bool:
    """Helper reusing the membership / visibility logic from apps/reports/views.py."""
    return bool(
        user
        and (
            getattr(user, "is_superuser", False)
            or getattr(user, "role", None) in (Role.ADMIN, Role.LEAD)
        )
    )


def severity_distribution(user: Any) -> dict[str, int]:
    """
    Returns severity counts across all Findings on Reports where `user`
    is a project member (per Phase 2's Project.members / Project.lead
    membership rules — reusing the SAME membership check already used by
    ReportViewSet's queryset filtering).

    Returns: {"critical": int, "high": int, "medium": int, "low": int,
              "info": int}

    Reuses Finding.severity (the model property from Phase 3, which
    already handles override-vs-derived correctly). Iterates findings
    and buckets by their .severity property to maintain strict consistency
    with Phase 3/4/7.
    """
    counts = {
        "critical": 0,
        "high": 0,
        "medium": 0,
        "low": 0,
        "info": 0,
    }

    if not user or not getattr(user, "is_authenticated", False):
        return counts

    # Filter reports by user visibility: admins/leads see all reports, analysts only their projects.
    if _is_admin_or_lead(user):
        reports_qs = Report.objects.all()
    else:
        reports_qs = Report.objects.filter(
            Q(project__lead=user) | Q(project__members=user)
        ).distinct()

    findings = Finding.objects.filter(report__in=reports_qs)

    for finding in findings:
        sev = str(finding.severity).lower()
        if sev in counts:
            counts[sev] += 1
        else:
            counts["info"] += 1

    return counts


def workload(user: Any) -> list[dict[str, Any]]:
    """
    Returns per-analyst report counts across projects this user leads
    (or, if user is admin, across ALL projects).

    Returns: [
      {"analyst_id": int, "analyst_name": str, "open_reports": int,
       "final_reports": int, "total_reports": int},
      ...
    ]

    "Open" = status in (draft, preview). "Final" = status == final.
    One row per analyst who is a member of at least one of the relevant
    projects — analysts with zero reports still appear with 0/0/0 (so a
    lead can see who is under-utilized, not just who is busy).
    """
    if not user or not getattr(user, "is_authenticated", False):
        return []

    # Scope projects: admin sees all projects, lead sees only projects where they are lead.
    # Defense-in-depth: non-lead/non-admin returns empty list.
    if getattr(user, "is_superuser", False) or getattr(user, "role", None) == Role.ADMIN:
        projects = Project.objects.all()
    elif getattr(user, "role", None) == Role.LEAD:
        projects = Project.objects.filter(lead=user)
    else:
        return []

    if not projects.exists():
        return []

    # Get all analysts/users who are members of at least one relevant project.
    analysts = User.objects.filter(member_projects__in=projects).distinct().order_by("id")

    results: list[dict[str, Any]] = []

    for analyst in analysts:
        # Design Decision:
        # Per Phase 2's data model, Report doesn't have a single "assigned analyst"
        # foreign key field — only Project.members[]. Therefore, we count a report
        # toward EVERY member of its parent project who is an analyst on that project.
        analyst_projects = projects.filter(members=analyst)
        reports = Report.objects.filter(project__in=analyst_projects)

        open_count = reports.filter(
            status__in=[ReportStatus.DRAFT, ReportStatus.PREVIEW]
        ).count()
        final_count = reports.filter(status=ReportStatus.FINAL).count()
        total_count = reports.count()

        analyst_name = analyst.get_full_name().strip() or analyst.email

        results.append({
            "analyst_id": analyst.id,
            "analyst_name": analyst_name,
            "open_reports": open_count,
            "final_reports": final_count,
            "total_reports": total_count,
        })

    return results


def overdue_reports(threshold_days: int) -> QuerySet[Report]:
    """
    Returns reports where test_end + threshold_days < today AND status
    is still draft or preview (not final).

    threshold_days is a PARAMETER, not read from settings inside this
    function — per Piece 8.7's later requirement that this be a
    configurable setting, this function is kept pure/testable by accepting
    the threshold as an argument. The CALLER (a future view in 8.3)
    reads the actual setting value and passes it in.

    Returns a QuerySet[Report] so callers can further filter or scope
    by lead/admin visibility without performing a second database query.
    """
    today = timezone.now().date()
    cutoff_date = today - timedelta(days=threshold_days)

    return Report.objects.filter(
        test_end__isnull=False,
        test_end__lt=cutoff_date,
        status__in=[ReportStatus.DRAFT, ReportStatus.PREVIEW],
    )
