"""
Dashboard API Views (Phase 8, Pieces 8.2 & 8.3).
"""
from __future__ import annotations

from django.conf import settings
from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.accounts.permissions import IsLeadOrAdmin
from apps.audit.models import AuditLog
from apps.clients.models import Client, Project
from apps.dashboard.services import (
    overdue_reports,
    severity_distribution,
    workload,
)
from apps.findings.models import Finding
from apps.reports.models import Report, ReportStatus


class DashboardMeView(APIView):
    """
    GET /api/dashboard/me
    Analyst-scoped dashboard endpoint returning:
      - my_projects: list of projects where user is lead or member
      - my_open_reports: draft/preview reports on those projects, ordered by test_end asc
      - severity_distribution: cross-report finding severity counts for this user
      - recent_activity: recent AuditLog actions performed by this user (most recent 20)
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user

        # 1. Projects where user is in members or is the lead
        projects = (
            Project.objects.filter(Q(lead=user) | Q(members=user))
            .select_related("client")
            .distinct()
            .order_by("name")
        )
        my_projects = [
            {
                "id": p.id,
                "name": p.name,
                "client_name": p.client.name if p.client else "",
            }
            for p in projects
        ]

        # 2. Open reports (draft/preview) on user's projects, ordered by test_end asc (soonest deadline first)
        open_reports = (
            Report.objects.filter(
                project__in=projects,
                status__in=[ReportStatus.DRAFT, ReportStatus.PREVIEW],
            )
            .select_related("project")
            .order_by("test_end", "id")
        )
        my_open_reports = [
            {
                "id": r.id,
                "title": r.title,
                "report_code": r.report_code,
                "status": r.status,
                "project_name": r.project.name if r.project else "",
                "test_end": r.test_end.isoformat() if r.test_end else None,
            }
            for r in open_reports
        ]

        # 3. Severity distribution (from Phase 8 Piece 8.1 services)
        sev_dist = severity_distribution(user)

        # 4. Recent activity (most recent 20 audit events by this user)
        recent_logs = (
            AuditLog.objects.filter(actor=user)
            .select_related("actor")
            .order_by("-ts")[:20]
        )
        recent_activity = [
            {
                "action": log.action,
                "object_type": log.object_type,
                "object_repr": log.object_repr,
                "ts": log.ts.isoformat(),
                "actor_name": (
                    log.actor.get_full_name().strip() or log.actor.email
                )
                if log.actor
                else "",
            }
            for log in recent_logs
        ]

        return Response(
            {
                "my_projects": my_projects,
                "my_open_reports": my_open_reports,
                "severity_distribution": sev_dist,
                "recent_activity": recent_activity,
            },
            status=status.HTTP_200_OK,
        )


class DashboardTeamView(APIView):
    """
    GET /api/dashboard/team
    Lead/Admin-scoped dashboard endpoint returning:
      - scope: "lead" or "admin"
      - team_workload: per-analyst workload counts (scoped to led projects for lead, all for admin)
      - overdue_reports: reports where test_end + threshold < today (scoped to led projects for lead, all for admin)
      - tool_wide_stats: total clients, projects, reports, findings, severity_distribution (ADMIN ONLY)
    """

    permission_classes = [IsAuthenticated, IsLeadOrAdmin]

    def get(self, request):
        user = request.user
        is_admin = bool(
            user.is_superuser or getattr(user, "role", None) == Role.ADMIN
        )
        scope = "admin" if is_admin else "lead"

        # 1. Team workload (reusing 8.1 workload service function)
        team_workload = workload(user)

        # 2. Overdue reports (configurable threshold from settings, default 7)
        threshold_days = getattr(settings, "OVERDUE_THRESHOLD_DAYS", 7)
        today = timezone.now().date()

        overdue_qs = overdue_reports(threshold_days=threshold_days).select_related("project")
        if not is_admin:
            overdue_qs = overdue_qs.filter(project__lead=user)

        overdue_qs = overdue_qs.order_by("test_end", "id")

        # Design Decision:
        # days_overdue is computed as (today - test_end).days, representing the total
        # number of elapsed calendar days since the assessment test_end passed.
        overdue_list = [
            {
                "id": r.id,
                "title": r.title,
                "report_code": r.report_code,
                "project_name": r.project.name if r.project else "",
                "test_end": r.test_end.isoformat() if r.test_end else "",
                "days_overdue": (today - r.test_end).days if r.test_end else 0,
            }
            for r in overdue_qs
        ]

        response_data = {
            "scope": scope,
            "team_workload": team_workload,
            "overdue_reports": overdue_list,
        }

        # 3. Tool-wide stats (ADMIN ONLY — omitted for lead)
        if is_admin:
            response_data["tool_wide_stats"] = {
                "total_clients": Client.objects.count(),
                "total_projects": Project.objects.count(),
                "total_reports": Report.objects.count(),
                "total_findings": Finding.objects.count(),
                "severity_distribution": severity_distribution(user),
            }

        return Response(response_data, status=status.HTTP_200_OK)
