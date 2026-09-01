"""Tests for Admin AI Call Viewer API (Phase 9, Piece 9.8)."""
from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.ai.models import AICall
from apps.clients.models import Client, Project
from apps.findings.models import Finding
from apps.reports.models import Report, ReportType

User = get_user_model()


@pytest.mark.django_db
class TestAdminAICallViewer:
    @pytest.fixture(autouse=True)
    def setup(self):
        self.admin = User.objects.create_user(
            email="admin_tester@csu.com",
            password="Admin@123",
            role=Role.ADMIN,
            is_staff=True,
            is_superuser=True,
        )
        self.lead = User.objects.create_user(
            email="lead_tester@csu.com",
            password="Lead@123",
            role=Role.LEAD,
        )
        self.analyst = User.objects.create_user(
            email="analyst_tester@csu.com",
            password="Analyst@123",
            role=Role.ANALYST,
        )

        self.client_obj = Client.objects.create(name="Admin Viewer Corp", code="AVC")
        self.project = Project.objects.create(name="Eng 1", client=self.client_obj, lead=self.lead)
        self.report = Report.objects.create(
            project=self.project,
            title="Rep 1",
            report_code="AVC-REP-01",
            type=ReportType.CERTIN_OLPST,
            submitter=self.analyst,
        )
        self.finding = Finding.objects.create(
            report=self.report,
            name="SQL Injection",
            description="SQLi vulnerability on parameter id",
            vuln_path_port_url="https://[REDACTED_IP]/api",
            serial_no=1,
        )

        from datetime import timedelta
        from django.utils import timezone
        now = timezone.now()

        # Create sample AICall records with distinct timestamps
        self.call1 = AICall.objects.create(
            actor=self.analyst,
            feature=AICall.Feature.RECOMMENDATIONS,
            provider=AICall.Provider.HUGGINGFACE,
            model="Qwen/Qwen3-4B-Instruct-2507:nscale",
            prompt_version="v1",
            finding=self.finding,
            report=None,
            input_redacted="Remediate SQLi on [REDACTED_IP]",
            input_hash="hash1234567890",
            output="Use parameterized queries.",
            succeeded=True,
            latency_ms=1200,
        )
        self.call1.ts = now - timedelta(minutes=10)
        self.call1.save(update_fields=["ts"])

        self.call2 = AICall.objects.create(
            actor=self.lead,
            feature=AICall.Feature.EXECUTIVE_SUMMARY,
            provider=AICall.Provider.HUGGINGFACE,
            model="Qwen/Qwen3-4B-Instruct-2507:nscale",
            prompt_version="v1",
            finding=None,
            report=self.report,
            input_redacted="Executive summary for [REDACTED_HOSTNAME]",
            input_hash="hash9876543210",
            output="Overall high risk.",
            succeeded=True,
            latency_ms=2500,
        )
        self.call2.ts = now - timedelta(minutes=5)
        self.call2.save(update_fields=["ts"])

        self.call3 = AICall.objects.create(
            actor=self.analyst,
            feature=AICall.Feature.POLISH_DESCRIPTION,
            provider=AICall.Provider.HUGGINGFACE,
            model="Qwen/Qwen3-4B-Instruct-2507:nscale",
            prompt_version="v1",
            finding=self.finding,
            report=None,
            input_redacted="Raw description with [REDACTED_EMAIL]",
            input_hash="hashfailed123",
            output="",
            succeeded=False,
            error_message="Provider timeout after 60s",
            latency_ms=60000,
        )
        self.call3.ts = now
        self.call3.save(update_fields=["ts"])

        self.client = APIClient()

    def test_unauthenticated_request_returns_401(self):
        res = self.client.get("/api/admin/ai-calls")
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

    def test_non_admin_users_are_forbidden_403(self):
        self.client.force_authenticate(user=self.analyst)
        res = self.client.get("/api/admin/ai-calls")
        assert res.status_code == status.HTTP_403_FORBIDDEN

        self.client.force_authenticate(user=self.lead)
        res = self.client.get("/api/admin/ai-calls")
        assert res.status_code == status.HTTP_403_FORBIDDEN

    def test_admin_can_list_all_ai_calls_newest_first(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.get("/api/admin/ai-calls")
        assert res.status_code == status.HTTP_200_OK

        data = res.json()
        assert "results" in data
        assert data["count"] == 3
        # Ordered by newest first (call3, call2, call1)
        results = data["results"]
        assert results[0]["id"] == self.call3.id
        assert results[1]["id"] == self.call2.id
        assert results[2]["id"] == self.call1.id

    def test_filter_by_feature(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.get("/api/admin/ai-calls?feature=recommendations")
        assert res.status_code == status.HTTP_200_OK
        data = res.json()
        assert data["count"] == 1
        assert data["results"][0]["id"] == self.call1.id

    def test_filter_by_succeeded_status(self):
        self.client.force_authenticate(user=self.admin)
        # Succeeded calls only
        res = self.client.get("/api/admin/ai-calls?succeeded=true")
        assert res.status_code == status.HTTP_200_OK
        data = res.json()
        assert data["count"] == 2
        assert all(r["succeeded"] is True for r in data["results"])

        # Failed calls only
        res = self.client.get("/api/admin/ai-calls?succeeded=false")
        assert res.status_code == status.HTTP_200_OK
        data = res.json()
        assert data["count"] == 1
        assert data["results"][0]["id"] == self.call3.id
        assert data["results"][0]["succeeded"] is False
        assert data["results"][0]["error_message"] == "Provider timeout after 60s"

    def test_filter_by_finding_and_report_id(self):
        self.client.force_authenticate(user=self.admin)
        # Finding filter
        res = self.client.get(f"/api/admin/ai-calls?finding_id={self.finding.id}")
        assert res.status_code == status.HTTP_200_OK
        data = res.json()
        assert data["count"] == 2

        # Report filter
        res = self.client.get(f"/api/admin/ai-calls?report_id={self.report.id}")
        assert res.status_code == status.HTTP_200_OK
        data = res.json()
        assert data["count"] == 1
        assert data["results"][0]["id"] == self.call2.id

    def test_filter_by_actor(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.get(f"/api/admin/ai-calls?actor={self.lead.id}")
        assert res.status_code == status.HTTP_200_OK
        data = res.json()
        assert data["count"] == 1
        assert data["results"][0]["actor"] == self.lead.id

    def test_combined_filters(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.get(
            f"/api/admin/ai-calls?feature=recommendations&succeeded=true&finding_id={self.finding.id}"
        )
        assert res.status_code == status.HTTP_200_OK
        data = res.json()
        assert data["count"] == 1
        assert data["results"][0]["id"] == self.call1.id

    def test_privacy_input_redacted_only(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.get("/api/admin/ai-calls")
        assert res.status_code == status.HTTP_200_OK
        data = res.json()
        for call in data["results"]:
            assert "input_redacted" in call
            assert "input_hash" in call
            assert "raw_input" not in call
            assert "input" not in call
