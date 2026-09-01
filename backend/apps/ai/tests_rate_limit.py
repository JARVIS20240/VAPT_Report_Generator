"""Unit tests for AI per-user hourly rate limiting (Phase 9, Piece 9.6)."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.ai.models import AICall
from apps.clients.models import Client, Project
from apps.findings.models import Finding
from apps.reports.models import Report, ReportType

User = get_user_model()


class AIRateLimitTests(TestCase):
    """Test suite for AI request rate limiting."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()

        # Users
        self.user_a = User.objects.create_user(
            email="usera@example.com",
            password="password123",
            role=Role.ANALYST,
            first_name="User",
            last_name="A",
        )
        self.user_b = User.objects.create_user(
            email="userb@example.com",
            password="password123",
            role=Role.ANALYST,
            first_name="User",
            last_name="B",
        )

        # Clients and Projects
        self.client_obj = Client.objects.create(name="Acme Corp", code="ACME")
        self.project = Project.objects.create(
            client=self.client_obj,
            name="Assessment",
            lead=self.user_a,
        )
        self.project.members.add(self.user_b)

        # Report & Finding
        self.report = Report.objects.create(
            project=self.project,
            title="VAPT Report",
            report_code="ACME-01",
            type=ReportType.CERTIN_OLPST,
            submitter=self.user_a,
        )
        self.finding = Finding.objects.create(
            report=self.report,
            name="SQL Injection",
            description="Vulnerable endpoint",
            serial_no=1,
        )

    def tearDown(self):
        cache.clear()

    @override_settings(AI_RATE_LIMIT_PER_HOUR=3)
    @patch("apps.ai.views.HuggingFaceAIService")
    def test_rate_limit_allows_requests_under_limit(self, mock_service_cls):
        """Requests under the limit (1, 2, 3) succeed with 200 OK."""
        mock_instance = MagicMock()
        mock_instance.stream.return_value = iter(["ok"])
        mock_service_cls.return_value = mock_instance

        self.client.force_authenticate(user=self.user_a)

        for _ in range(3):
            response = self.client.post(
                "/api/ai/recommendations",
                {"finding_id": self.finding.id},
                format="json",
            )
            assert response.status_code == status.HTTP_200_OK
            _ = b"".join(response.streaming_content)

    @override_settings(AI_RATE_LIMIT_PER_HOUR=2)
    @patch("apps.ai.views.HuggingFaceAIService")
    def test_rate_limit_returns_429_when_exceeded(self, mock_service_cls):
        """3rd request when limit is 2 returns HTTP 429 Too Many Requests."""
        mock_instance = MagicMock()
        mock_instance.stream.return_value = iter(["ok"])
        mock_service_cls.return_value = mock_instance

        self.client.force_authenticate(user=self.user_a)

        # First 2 requests succeed
        for _ in range(2):
            r = self.client.post("/api/ai/recommendations", {"finding_id": self.finding.id}, format="json")
            assert r.status_code == status.HTTP_200_OK
            _ = b"".join(r.streaming_content)

        # 3rd request exceeds limit
        r3 = self.client.post("/api/ai/recommendations", {"finding_id": self.finding.id}, format="json")
        assert r3.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        assert "AI rate limit exceeded" in r3.data["detail"]

    @override_settings(AI_RATE_LIMIT_PER_HOUR=2)
    @patch("apps.ai.views.HuggingFaceAIService")
    def test_rate_limit_is_per_user(self, mock_service_cls):
        """User A exceeding limit does not block User B."""
        mock_instance = MagicMock()
        mock_instance.stream.return_value = iter(["ok"])
        mock_service_cls.return_value = mock_instance

        # User A exhausts their quota (2 requests)
        self.client.force_authenticate(user=self.user_a)
        for _ in range(2):
            r = self.client.post("/api/ai/recommendations", {"finding_id": self.finding.id}, format="json")
            assert r.status_code == status.HTTP_200_OK
            _ = b"".join(r.streaming_content)

        r_a_blocked = self.client.post("/api/ai/recommendations", {"finding_id": self.finding.id}, format="json")
        assert r_a_blocked.status_code == status.HTTP_429_TOO_MANY_REQUESTS

        # User B still has their full quota
        self.client.force_authenticate(user=self.user_b)
        r_b_ok = self.client.post("/api/ai/recommendations", {"finding_id": self.finding.id}, format="json")
        assert r_b_ok.status_code == status.HTTP_200_OK
        _ = b"".join(r_b_ok.streaming_content)

    @override_settings(AI_RATE_LIMIT_PER_HOUR=1)
    @patch("apps.ai.views.HuggingFaceAIService")
    def test_rate_limit_rejected_request_does_not_create_aicall(self, mock_service_cls):
        """A request blocked by rate limit does NOT create an AICall row."""
        mock_instance = MagicMock()
        mock_instance.stream.return_value = iter(["ok"])
        mock_service_cls.return_value = mock_instance

        self.client.force_authenticate(user=self.user_a)

        # 1st allowed request
        r1 = self.client.post("/api/ai/recommendations", {"finding_id": self.finding.id}, format="json")
        assert r1.status_code == status.HTTP_200_OK
        _ = b"".join(r1.streaming_content)
        assert AICall.objects.count() == 1

        # 2nd blocked request
        r2 = self.client.post("/api/ai/recommendations", {"finding_id": self.finding.id}, format="json")
        assert r2.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        # Still exactly 1 AICall row
        assert AICall.objects.count() == 1
