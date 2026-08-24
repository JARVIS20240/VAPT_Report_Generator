"""
Unit tests for dashboard pure aggregation services (Phase 8, Piece 8.1).
"""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import Role
from apps.audit.models import AuditLog
from apps.clients.models import Client, Project
from apps.dashboard.services import overdue_reports, severity_distribution, workload
from apps.findings.models import Finding
from apps.reports.models import Report, ReportStatus

User = get_user_model()


class DashboardServicesTests(TestCase):
    def setUp(self):
        # Users
        self.admin = User.objects.create_user(
            email="admin@example.com",
            password="password123",
            role=Role.ADMIN,
            first_name="Admin",
            last_name="User",
        )
        self.lead = User.objects.create_user(
            email="lead@example.com",
            password="password123",
            role=Role.LEAD,
            first_name="Lead",
            last_name="Tester",
        )
        self.analyst1 = User.objects.create_user(
            email="analyst1@example.com",
            password="password123",
            role=Role.ANALYST,
            first_name="Alice",
            last_name="Analyst",
        )
        self.analyst2 = User.objects.create_user(
            email="analyst2@example.com",
            password="password123",
            role=Role.ANALYST,
            first_name="Bob",
            last_name="Analyst",
        )
        self.analyst3 = User.objects.create_user(
            email="analyst3@example.com",
            password="password123",
            role=Role.ANALYST,
            first_name="Charlie",
            last_name="Analyst",
        )

        # Clients & Projects
        self.client_obj = Client.objects.create(
            name="Acme Corp", code="ACME", contact_email="contact@acme.com"
        )
        self.project1 = Project.objects.create(
            client=self.client_obj,
            name="Project Alpha",
            lead=self.lead,
        )
        self.project1.members.add(self.analyst1)

        self.project2 = Project.objects.create(
            client=self.client_obj,
            name="Project Beta",
            lead=self.lead,
        )
        self.project2.members.add(self.analyst2)

    # -------------------------------------------------------------------------
    # Severity Distribution Tests
    # -------------------------------------------------------------------------

    def test_severity_distribution_counts_across_multiple_reports(self):
        """Seed 2 reports for the same user with findings of different severities, confirm correct aggregate counts."""
        report1 = Report.objects.create(
            project=self.project1,
            title="Report 1",
            report_code="REP-001",
            submitter=self.analyst1,
        )
        report2 = Report.objects.create(
            project=self.project1,
            title="Report 2",
            report_code="REP-002",
            submitter=self.analyst1,
        )

        # Report 1 findings: 1 critical (cvss 9.8), 1 high (cvss 7.5), 1 low (cvss 2.0)
        Finding.objects.create(
            report=report1,
            name="SQL Injection",
            cvss_base=Decimal("9.8"),
            serial_no=1,
        )
        Finding.objects.create(
            report=report1,
            name="CSRF",
            cvss_base=Decimal("7.5"),
            serial_no=2,
        )
        Finding.objects.create(
            report=report1,
            name="Missing Header",
            cvss_base=Decimal("2.0"),
            serial_no=3,
        )

        # Report 2 findings: 1 critical via override, 1 medium (cvss 5.0), 1 info (cvss 0.0)
        Finding.objects.create(
            report=report2,
            name="Business Logic Flaw",
            cvss_base=Decimal("5.0"),
            severity_override="critical",
            serial_no=1,
        )
        Finding.objects.create(
            report=report2,
            name="XSS Stored",
            cvss_base=Decimal("5.5"),
            serial_no=2,
        )
        Finding.objects.create(
            report=report2,
            name="Info Leak",
            cvss_base=Decimal("0.0"),
            serial_no=3,
        )

        dist = severity_distribution(self.analyst1)
        self.assertEqual(
            dist,
            {
                "critical": 2,
                "high": 1,
                "medium": 1,
                "low": 1,
                "info": 1,
            },
        )

    def test_severity_distribution_scoped_to_user(self):
        """Seed a second user with their own separate reports/findings, confirm the first user's count doesn't include the second user's data."""
        # Analyst 1's report
        report1 = Report.objects.create(
            project=self.project1,
            title="Report Alpha",
            report_code="REP-A",
            submitter=self.analyst1,
        )
        Finding.objects.create(
            report=report1,
            name="Critical Finding",
            cvss_base=Decimal("9.5"),
            serial_no=1,
        )

        # Analyst 2's report (on Project Beta, where Analyst 1 is NOT a member)
        report2 = Report.objects.create(
            project=self.project2,
            title="Report Beta",
            report_code="REP-B",
            submitter=self.analyst2,
        )
        Finding.objects.create(
            report=report2,
            name="High Finding",
            cvss_base=Decimal("8.0"),
            serial_no=1,
        )
        Finding.objects.create(
            report=report2,
            name="Medium Finding",
            cvss_base=Decimal("6.0"),
            serial_no=2,
        )

        # Analyst 1 should only see their 1 critical finding
        dist1 = severity_distribution(self.analyst1)
        self.assertEqual(
            dist1,
            {
                "critical": 1,
                "high": 0,
                "medium": 0,
                "low": 0,
                "info": 0,
            },
        )

        # Analyst 2 should only see their 1 high, 1 medium
        dist2 = severity_distribution(self.analyst2)
        self.assertEqual(
            dist2,
            {
                "critical": 0,
                "high": 1,
                "medium": 1,
                "low": 0,
                "info": 0,
            },
        )

    def test_severity_distribution_admin_sees_all(self):
        """Confirm an admin user's distribution includes findings across ALL reports, not just ones they're a member of."""
        report1 = Report.objects.create(
            project=self.project1,
            title="Report Alpha",
            report_code="REP-A1",
            submitter=self.analyst1,
        )
        Finding.objects.create(
            report=report1,
            name="Critical Finding",
            cvss_base=Decimal("9.5"),
            serial_no=1,
        )

        report2 = Report.objects.create(
            project=self.project2,
            title="Report Beta",
            report_code="REP-B1",
            submitter=self.analyst2,
        )
        Finding.objects.create(
            report=report2,
            name="High Finding",
            cvss_base=Decimal("8.0"),
            serial_no=1,
        )

        admin_dist = severity_distribution(self.admin)
        self.assertEqual(
            admin_dist,
            {
                "critical": 1,
                "high": 1,
                "medium": 0,
                "low": 0,
                "info": 0,
            },
        )

    def test_severity_distribution_zero_findings(self):
        """A user with reports but no findings gets all-zero counts, no exception."""
        Report.objects.create(
            project=self.project1,
            title="Empty Report",
            report_code="REP-EMPTY",
            submitter=self.analyst1,
        )
        dist = severity_distribution(self.analyst1)
        self.assertEqual(
            dist,
            {
                "critical": 0,
                "high": 0,
                "medium": 0,
                "low": 0,
                "info": 0,
            },
        )

    # -------------------------------------------------------------------------
    # Workload Tests
    # -------------------------------------------------------------------------

    def test_workload_counts_per_analyst(self):
        """Seed a lead with 2 analysts on different projects, confirm correct open/final counts per analyst."""
        # Project 1 has Analyst 1
        Report.objects.create(
            project=self.project1,
            title="Draft Rep 1",
            report_code="D1",
            status=ReportStatus.DRAFT,
            submitter=self.analyst1,
        )
        Report.objects.create(
            project=self.project1,
            title="Preview Rep 1",
            report_code="P1",
            status=ReportStatus.PREVIEW,
            submitter=self.analyst1,
        )
        Report.objects.create(
            project=self.project1,
            title="Final Rep 1",
            report_code="F1",
            status=ReportStatus.FINAL,
            submitter=self.analyst1,
        )

        # Project 2 has Analyst 2
        Report.objects.create(
            project=self.project2,
            title="Draft Rep 2",
            report_code="D2",
            status=ReportStatus.DRAFT,
            submitter=self.analyst2,
        )
        Report.objects.create(
            project=self.project2,
            title="Final Rep 2",
            report_code="F2",
            status=ReportStatus.FINAL,
            submitter=self.analyst2,
        )

        workload_data = workload(self.lead)

        # Find analyst 1 and 2 in list
        a1_data = next((item for item in workload_data if item["analyst_id"] == self.analyst1.id), None)
        a2_data = next((item for item in workload_data if item["analyst_id"] == self.analyst2.id), None)

        self.assertIsNotNone(a1_data)
        self.assertEqual(a1_data["analyst_name"], "Alice Analyst")
        self.assertEqual(a1_data["open_reports"], 2)
        self.assertEqual(a1_data["final_reports"], 1)
        self.assertEqual(a1_data["total_reports"], 3)

        self.assertIsNotNone(a2_data)
        self.assertEqual(a2_data["analyst_name"], "Bob Analyst")
        self.assertEqual(a2_data["open_reports"], 1)
        self.assertEqual(a2_data["final_reports"], 1)
        self.assertEqual(a2_data["total_reports"], 2)

    def test_workload_includes_zero_report_analysts(self):
        """An analyst who is a project member but has created zero reports still appears with 0s."""
        # Add Analyst 3 to Project 1, but create no reports for project 1
        self.project1.members.add(self.analyst3)

        workload_data = workload(self.lead)
        a3_data = next((item for item in workload_data if item["analyst_id"] == self.analyst3.id), None)

        self.assertIsNotNone(a3_data)
        self.assertEqual(a3_data["analyst_id"], self.analyst3.id)
        self.assertEqual(a3_data["open_reports"], 0)
        self.assertEqual(a3_data["final_reports"], 0)
        self.assertEqual(a3_data["total_reports"], 0)

    # -------------------------------------------------------------------------
    # Overdue Reports Tests
    # -------------------------------------------------------------------------

    def test_overdue_reports_respects_threshold(self):
        """A report with test_end 10 days ago is NOT overdue at threshold=14 but IS overdue at threshold=7."""
        today = timezone.now().date()
        ten_days_ago = today - timedelta(days=10)

        report = Report.objects.create(
            project=self.project1,
            title="Overdue Candidate",
            report_code="OD-1",
            status=ReportStatus.DRAFT,
            test_end=ten_days_ago,
            submitter=self.analyst1,
        )

        # Threshold = 14: test_end + 14 = +4 days from today -> NOT overdue
        overdue_14 = overdue_reports(threshold_days=14)
        self.assertFalse(overdue_14.filter(pk=report.pk).exists())

        # Threshold = 7: test_end + 7 = 3 days ago (< today) -> IS overdue
        overdue_7 = overdue_reports(threshold_days=7)
        self.assertTrue(overdue_7.filter(pk=report.pk).exists())

    def test_overdue_reports_excludes_final(self):
        """A report past the threshold but status=final is excluded."""
        today = timezone.now().date()
        twenty_days_ago = today - timedelta(days=20)

        final_report = Report.objects.create(
            project=self.project1,
            title="Completed Report",
            report_code="FIN-1",
            status=ReportStatus.FINAL,
            test_end=twenty_days_ago,
            submitter=self.analyst1,
        )

        overdue = overdue_reports(threshold_days=7)
        self.assertFalse(overdue.filter(pk=final_report.pk).exists())

    def test_overdue_reports_excludes_null_test_end(self):
        """A report with no test_end set doesn't crash and isn't included."""
        no_date_report = Report.objects.create(
            project=self.project1,
            title="No Date Report",
            report_code="ND-1",
            status=ReportStatus.DRAFT,
            test_end=None,
            submitter=self.analyst1,
        )

        overdue = overdue_reports(threshold_days=7)
        self.assertFalse(overdue.filter(pk=no_date_report.pk).exists())


class DashboardMeAPITests(APITestCase):
    def setUp(self):
        # Users
        self.admin = User.objects.create_user(
            email="admin_api@example.com",
            password="password123",
            role=Role.ADMIN,
            first_name="Admin",
            last_name="User",
        )
        self.lead = User.objects.create_user(
            email="lead_api@example.com",
            password="password123",
            role=Role.LEAD,
            first_name="Lead",
            last_name="Tester",
        )
        self.analyst1 = User.objects.create_user(
            email="analyst1_api@example.com",
            password="password123",
            role=Role.ANALYST,
            first_name="Alice",
            last_name="Analyst",
        )
        self.analyst2 = User.objects.create_user(
            email="analyst2_api@example.com",
            password="password123",
            role=Role.ANALYST,
            first_name="Bob",
            last_name="Analyst",
        )
        self.fresh_user = User.objects.create_user(
            email="fresh_api@example.com",
            password="password123",
            role=Role.ANALYST,
            first_name="Fresh",
            last_name="User",
        )

        # Clients & Projects
        self.client_obj = Client.objects.create(
            name="Acme Corp", code="ACME-API", contact_email="contact@acme.com"
        )
        self.project1 = Project.objects.create(
            client=self.client_obj,
            name="Project Alpha",
            lead=self.lead,
        )
        self.project1.members.add(self.analyst1)

        self.project2 = Project.objects.create(
            client=self.client_obj,
            name="Project Beta",
            lead=self.lead,
        )
        self.project2.members.add(self.analyst2)

    def test_dashboard_me_requires_auth(self):
        """Unauthenticated request -> 401."""
        response = self.client.get("/api/dashboard/me")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_dashboard_me_returns_own_projects_only(self):
        """Analyst A's response does not include Analyst B's projects."""
        self.client.force_authenticate(user=self.analyst1)
        response = self.client.get("/api/dashboard/me")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        project_ids = [p["id"] for p in response.data["my_projects"]]
        self.assertIn(self.project1.id, project_ids)
        self.assertNotIn(self.project2.id, project_ids)

        project_data = next(p for p in response.data["my_projects"] if p["id"] == self.project1.id)
        self.assertEqual(project_data["name"], "Project Alpha")
        self.assertEqual(project_data["client_name"], "Acme Corp")

    def test_dashboard_me_open_reports_excludes_final(self):
        """A final-status report does not appear in my_open_reports; only draft and preview do."""
        draft_rep = Report.objects.create(
            project=self.project1,
            title="Draft Report",
            report_code="REP-DRAFT",
            status=ReportStatus.DRAFT,
            submitter=self.analyst1,
        )
        preview_rep = Report.objects.create(
            project=self.project1,
            title="Preview Report",
            report_code="REP-PREV",
            status=ReportStatus.PREVIEW,
            submitter=self.analyst1,
        )
        final_rep = Report.objects.create(
            project=self.project1,
            title="Final Report",
            report_code="REP-FINAL",
            status=ReportStatus.FINAL,
            submitter=self.analyst1,
        )

        self.client.force_authenticate(user=self.analyst1)
        response = self.client.get("/api/dashboard/me")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        open_report_ids = [r["id"] for r in response.data["my_open_reports"]]
        self.assertIn(draft_rep.id, open_report_ids)
        self.assertIn(preview_rep.id, open_report_ids)
        self.assertNotIn(final_rep.id, open_report_ids)

    def test_dashboard_me_severity_distribution_matches_service(self):
        """Cross-check the endpoint's severity_distribution value against calling the 8.1 service function directly."""
        report = Report.objects.create(
            project=self.project1,
            title="Findings Report",
            report_code="REP-FINDINGS",
            submitter=self.analyst1,
        )
        Finding.objects.create(
            report=report,
            name="SQL Injection",
            cvss_base=Decimal("9.8"),
            serial_no=1,
        )
        Finding.objects.create(
            report=report,
            name="XSS",
            cvss_base=Decimal("6.5"),
            serial_no=2,
        )
        Finding.objects.create(
            report=report,
            name="Info Leak",
            cvss_base=Decimal("0.0"),
            serial_no=3,
        )

        expected_distribution = severity_distribution(self.analyst1)

        self.client.force_authenticate(user=self.analyst1)
        response = self.client.get("/api/dashboard/me")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["severity_distribution"], expected_distribution)

    def test_dashboard_me_recent_activity_scoped_to_actor(self):
        """Confirm another user's audit entries don't leak into this user's recent_activity."""
        log1 = AuditLog.objects.create(
            actor=self.analyst1,
            action="create",
            object_type="findings.Finding",
            object_id="1",
            object_repr="#1 SQL Injection",
        )
        log2 = AuditLog.objects.create(
            actor=self.analyst2,
            action="create",
            object_type="findings.Finding",
            object_id="2",
            object_repr="#2 Other Finding",
        )

        self.client.force_authenticate(user=self.analyst1)
        response = self.client.get("/api/dashboard/me")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        activity_reprs = [a["object_repr"] for a in response.data["recent_activity"]]
        self.assertIn("#1 SQL Injection", activity_reprs)
        self.assertNotIn("#2 Other Finding", activity_reprs)

    def test_dashboard_me_empty_state(self):
        """A user with zero projects/reports/findings gets a well-formed response with empty lists and zero counts."""
        self.client.force_authenticate(user=self.fresh_user)
        response = self.client.get("/api/dashboard/me")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["my_projects"], [])
        self.assertEqual(response.data["my_open_reports"], [])
        self.assertEqual(
            response.data["severity_distribution"],
            {
                "critical": 0,
                "high": 0,
                "medium": 0,
                "low": 0,
                "info": 0,
            },
        )
        self.assertEqual(response.data["recent_activity"], [])


class DashboardTeamAPITests(APITestCase):
    def setUp(self):
        # Users with distinct roles
        self.admin = User.objects.create_user(
            email="admin_team@example.com",
            password="password123",
            role=Role.ADMIN,
            first_name="Admin",
            last_name="Boss",
        )
        self.lead_a = User.objects.create_user(
            email="lead_a@example.com",
            password="password123",
            role=Role.LEAD,
            first_name="Alice",
            last_name="Lead",
        )
        self.lead_b = User.objects.create_user(
            email="lead_b@example.com",
            password="password123",
            role=Role.LEAD,
            first_name="Bob",
            last_name="Lead",
        )
        self.analyst_a = User.objects.create_user(
            email="analyst_a@example.com",
            password="password123",
            role=Role.ANALYST,
            first_name="Aaron",
            last_name="Analyst",
        )
        self.analyst_b = User.objects.create_user(
            email="analyst_b@example.com",
            password="password123",
            role=Role.ANALYST,
            first_name="Betty",
            last_name="Analyst",
        )
        self.viewer = User.objects.create_user(
            email="viewer_team@example.com",
            password="password123",
            role=Role.VIEWER,
            first_name="Victor",
            last_name="Viewer",
        )

        # Clients & Projects
        self.client_a = Client.objects.create(
            name="Client Alpha", code="ALPHA", contact_email="alpha@example.com"
        )
        self.client_b = Client.objects.create(
            name="Client Beta", code="BETA", contact_email="beta@example.com"
        )

        self.project_a = Project.objects.create(
            client=self.client_a,
            name="Project Alpha",
            lead=self.lead_a,
        )
        self.project_a.members.add(self.analyst_a)

        self.project_b = Project.objects.create(
            client=self.client_b,
            name="Project Beta",
            lead=self.lead_b,
        )
        self.project_b.members.add(self.analyst_b)

    def test_dashboard_team_requires_lead_or_admin(self):
        """An Analyst gets 403; a Viewer gets 403; unauthenticated gets 401; Lead and Admin get 200."""
        # Unauthenticated
        res = self.client.get("/api/dashboard/team")
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

        # Analyst
        self.client.force_authenticate(user=self.analyst_a)
        res = self.client.get("/api/dashboard/team")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        # Viewer
        self.client.force_authenticate(user=self.viewer)
        res = self.client.get("/api/dashboard/team")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        # Lead
        self.client.force_authenticate(user=self.lead_a)
        res = self.client.get("/api/dashboard/team")
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        # Admin
        self.client.force_authenticate(user=self.admin)
        res = self.client.get("/api/dashboard/team")
        self.assertEqual(res.status_code, status.HTTP_200_OK)

    def test_dashboard_team_lead_sees_only_own_team(self):
        """Lead A's workload/overdue data does not include Lead B's team's reports."""
        today = timezone.now().date()
        ten_days_ago = today - timedelta(days=10)

        # Report on Project A (Lead A)
        rep_a = Report.objects.create(
            project=self.project_a,
            title="Report A",
            report_code="REP-A",
            status=ReportStatus.DRAFT,
            test_end=ten_days_ago,
            submitter=self.analyst_a,
        )
        # Report on Project B (Lead B)
        rep_b = Report.objects.create(
            project=self.project_b,
            title="Report B",
            report_code="REP-B",
            status=ReportStatus.DRAFT,
            test_end=ten_days_ago,
            submitter=self.analyst_b,
        )

        self.client.force_authenticate(user=self.lead_a)
        res = self.client.get("/api/dashboard/team")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["scope"], "lead")

        # Workload only has Analyst A
        workload_analyst_ids = [w["analyst_id"] for w in res.data["team_workload"]]
        self.assertIn(self.analyst_a.id, workload_analyst_ids)
        self.assertNotIn(self.analyst_b.id, workload_analyst_ids)

        # Overdue reports only has Report A
        overdue_ids = [r["id"] for r in res.data["overdue_reports"]]
        self.assertIn(rep_a.id, overdue_ids)
        self.assertNotIn(rep_b.id, overdue_ids)

    def test_dashboard_team_admin_sees_tool_wide(self):
        """An admin's response includes reports/projects beyond any single lead's team."""
        today = timezone.now().date()
        ten_days_ago = today - timedelta(days=10)

        rep_a = Report.objects.create(
            project=self.project_a,
            title="Report A",
            report_code="REP-A2",
            status=ReportStatus.DRAFT,
            test_end=ten_days_ago,
            submitter=self.analyst_a,
        )
        rep_b = Report.objects.create(
            project=self.project_b,
            title="Report B",
            report_code="REP-B2",
            status=ReportStatus.DRAFT,
            test_end=ten_days_ago,
            submitter=self.analyst_b,
        )

        self.client.force_authenticate(user=self.admin)
        res = self.client.get("/api/dashboard/team")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["scope"], "admin")

        # Workload includes both Analyst A and Analyst B
        workload_analyst_ids = [w["analyst_id"] for w in res.data["team_workload"]]
        self.assertIn(self.analyst_a.id, workload_analyst_ids)
        self.assertIn(self.analyst_b.id, workload_analyst_ids)

        # Overdue includes both Report A and Report B
        overdue_ids = [r["id"] for r in res.data["overdue_reports"]]
        self.assertIn(rep_a.id, overdue_ids)
        self.assertIn(rep_b.id, overdue_ids)

    def test_dashboard_team_lead_omits_tool_wide_stats(self):
        """Confirm the lead response correctly excludes tool_wide_stats."""
        self.client.force_authenticate(user=self.lead_a)
        res = self.client.get("/api/dashboard/team")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["scope"], "lead")
        self.assertNotIn("tool_wide_stats", res.data)

    def test_dashboard_team_admin_includes_tool_wide_stats(self):
        """Confirm the admin response's tool_wide_stats numbers are correct against a hand-count."""
        rep = Report.objects.create(
            project=self.project_a,
            title="Report With Findings",
            report_code="REP-TW",
            status=ReportStatus.DRAFT,
            submitter=self.analyst_a,
        )
        Finding.objects.create(
            report=rep,
            name="Critical Finding",
            cvss_base=Decimal("9.5"),
            serial_no=1,
        )
        Finding.objects.create(
            report=rep,
            name="High Finding",
            cvss_base=Decimal("7.5"),
            serial_no=2,
        )

        self.client.force_authenticate(user=self.admin)
        res = self.client.get("/api/dashboard/team")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["scope"], "admin")
        self.assertIn("tool_wide_stats", res.data)

        stats = res.data["tool_wide_stats"]
        self.assertEqual(stats["total_clients"], Client.objects.count())
        self.assertEqual(stats["total_projects"], Project.objects.count())
        self.assertEqual(stats["total_reports"], Report.objects.count())
        self.assertEqual(stats["total_findings"], Finding.objects.count())
        self.assertEqual(stats["severity_distribution"]["critical"], 1)
        self.assertEqual(stats["severity_distribution"]["high"], 1)

    def test_dashboard_team_overdue_reports_shape(self):
        """Confirm days_overdue is a sensible positive integer and boundary condition is verified."""
        today = timezone.now().date()
        ten_days_ago = today - timedelta(days=10)
        eight_days_ago = today - timedelta(days=8)
        seven_days_ago = today - timedelta(days=7)

        # Overdue report (10 days ago, threshold 7: 10 > 7 -> overdue)
        rep_10 = Report.objects.create(
            project=self.project_a,
            title="10 Days Ago Report",
            report_code="REP-10D",
            status=ReportStatus.DRAFT,
            test_end=ten_days_ago,
            submitter=self.analyst_a,
        )
        # Overdue report (8 days ago, threshold 7: 8 > 7 -> overdue)
        rep_8 = Report.objects.create(
            project=self.project_a,
            title="8 Days Ago Report",
            report_code="REP-8D",
            status=ReportStatus.DRAFT,
            test_end=eight_days_ago,
            submitter=self.analyst_a,
        )
        # Boundary report (7 days ago, threshold 7: test_end + 7 == today, not strictly < today -> NOT overdue)
        rep_7 = Report.objects.create(
            project=self.project_a,
            title="7 Days Ago Report",
            report_code="REP-7D",
            status=ReportStatus.DRAFT,
            test_end=seven_days_ago,
            submitter=self.analyst_a,
        )

        self.client.force_authenticate(user=self.admin)
        res = self.client.get("/api/dashboard/team")
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        overdue_dict = {r["id"]: r for r in res.data["overdue_reports"]}

        # rep_10 should be present
        self.assertIn(rep_10.id, overdue_dict)
        item_10 = overdue_dict[rep_10.id]
        self.assertEqual(item_10["title"], "10 Days Ago Report")
        self.assertEqual(item_10["report_code"], "REP-10D")
        self.assertEqual(item_10["project_name"], "Project Alpha")
        self.assertEqual(item_10["test_end"], ten_days_ago.isoformat())
        self.assertEqual(item_10["days_overdue"], 10)

        # rep_8 should be present
        self.assertIn(rep_8.id, overdue_dict)
        item_8 = overdue_dict[rep_8.id]
        self.assertEqual(item_8["days_overdue"], 8)

        # rep_7 should NOT be present (boundary condition)
        self.assertNotIn(rep_7.id, overdue_dict)

    @override_settings(OVERDUE_THRESHOLD_DAYS=3)
    def test_overdue_threshold_setting_respected(self):
        """Override settings.OVERDUE_THRESHOLD_DAYS to 3 and confirm reports older than 3 days become overdue."""
        today = timezone.now().date()
        five_days_ago = today - timedelta(days=5)
        two_days_ago = today - timedelta(days=2)

        # 5 days ago (> 3 days -> overdue with threshold 3, but wouldn't be with threshold 7)
        rep_5d = Report.objects.create(
            project=self.project_a,
            title="5 Days Ago Report",
            report_code="REP-5D",
            status=ReportStatus.DRAFT,
            test_end=five_days_ago,
            submitter=self.analyst_a,
        )
        # 2 days ago (< 3 days -> not overdue)
        rep_2d = Report.objects.create(
            project=self.project_a,
            title="2 Days Ago Report",
            report_code="REP-2D",
            status=ReportStatus.DRAFT,
            test_end=two_days_ago,
            submitter=self.analyst_a,
        )

        self.client.force_authenticate(user=self.admin)
        res = self.client.get("/api/dashboard/team")
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        overdue_ids = [r["id"] for r in res.data["overdue_reports"]]
        self.assertIn(rep_5d.id, overdue_ids)
        self.assertNotIn(rep_2d.id, overdue_ids)



