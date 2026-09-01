"""Unit tests for AICall audit record writing and privacy constraints (Phase 9, Piece 9.6)."""
from __future__ import annotations

import hashlib
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.ai.models import AICall
from apps.clients.models import Client, Project
from apps.findings.models import Finding
from apps.reports.models import Report, ReportType

User = get_user_model()


class AICallAuditTests(TestCase):
    """Test suite for AICall audit persistence and privacy."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()

        self.user = User.objects.create_user(
            email="auditor@example.com",
            password="password123",
            role=Role.ANALYST,
            first_name="Auditor",
            last_name="User",
        )

        self.client_obj = Client.objects.create(name="Audit Target Corp", code="ATC")
        self.project = Project.objects.create(
            client=self.client_obj,
            name="Security Assessment",
            lead=self.user,
        )

        self.report = Report.objects.create(
            project=self.project,
            title="Comprehensive VAPT Report",
            report_code="ATC-2026-01",
            type=ReportType.CERTIN_OLPST,
            submitter=self.user,
        )

        self.finding = Finding.objects.create(
            report=self.report,
            name="Remote Code Execution",
            description="Target server at https://192.168.10.25/upload on host internal.client-example.com managed by admin@client-example.com.",
            vuln_path_port_url="https://192.168.10.25/upload",
            cve_id="CVE-2026-12345",
            cwe_ids=["CWE-78"],
            cvss_base=9.8,
            serial_no=1,
        )

    def tearDown(self):
        cache.clear()

    @patch("apps.ai.views.HuggingFaceAIService")
    def test_successful_recommendations_creates_aicall(self, mock_service_cls):
        """POST recommendations creates an AICall with feature=recommendations and finding link."""
        mock_instance = MagicMock()
        mock_instance.default_model = "Qwen/Qwen3-4B-Instruct-2507:nscale"
        mock_instance.stream.return_value = iter(["1. Sanitize file uploads."])
        mock_service_cls.return_value = mock_instance

        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/ai/recommendations",
            {"finding_id": self.finding.id},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        _ = b"".join(response.streaming_content)

        call = AICall.objects.get()
        assert call.actor == self.user
        assert call.feature == AICall.Feature.RECOMMENDATIONS
        assert call.provider == AICall.Provider.HUGGINGFACE
        assert call.model == "Qwen/Qwen3-4B-Instruct-2507:nscale"
        assert call.prompt_version == "v3"
        assert call.finding == self.finding
        assert call.report is None
        assert call.succeeded is True
        assert call.accepted is None
        assert call.output == "1. Sanitize file uploads."
        assert call.latency_ms is not None
        assert call.latency_ms >= 0

    @patch("apps.ai.views.HuggingFaceAIService")
    def test_successful_polish_creates_aicall(self, mock_service_cls):
        """POST polish-description creates an AICall with feature=polish_description."""
        mock_instance = MagicMock()
        mock_instance.default_model = "Qwen/Qwen3-4B-Instruct-2507:nscale"
        mock_instance.stream.return_value = iter(["Polished text description."])
        mock_service_cls.return_value = mock_instance

        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/ai/polish-description",
            {"finding_id": self.finding.id, "raw_text": "notes to polish"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        _ = b"".join(response.streaming_content)

        call = AICall.objects.get()
        assert call.actor == self.user
        assert call.feature == AICall.Feature.POLISH_DESCRIPTION
        assert call.finding == self.finding
        assert call.report is None
        assert call.output == "Polished text description."
        assert call.succeeded is True

    @patch("apps.ai.views.HuggingFaceAIService")
    def test_successful_executive_summary_creates_aicall(self, mock_service_cls):
        """POST executive-summary creates an AICall with feature=executive_summary and report link."""
        mock_instance = MagicMock()
        mock_instance.default_model = "Qwen/Qwen3-4B-Instruct-2507:nscale"
        mock_instance.stream.return_value = iter(["Executive summary content."])
        mock_service_cls.return_value = mock_instance

        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/ai/executive-summary",
            {"report_id": self.report.id},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        _ = b"".join(response.streaming_content)

        call = AICall.objects.get()
        assert call.actor == self.user
        assert call.feature == AICall.Feature.EXECUTIVE_SUMMARY
        assert call.report == self.report
        assert call.finding is None
        assert call.output == "Executive summary content."
        assert call.succeeded is True

    @patch("apps.ai.views.HuggingFaceAIService")
    def test_aicall_stores_redacted_input_only_and_hash(self, mock_service_cls):
        """Verify sensitive values are absent from input_redacted and input_hash matches sha256."""
        mock_instance = MagicMock()
        mock_instance.stream.return_value = iter(["ok"])
        mock_service_cls.return_value = mock_instance

        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/ai/recommendations",
            {"finding_id": self.finding.id},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        _ = b"".join(response.streaming_content)

        call = AICall.objects.get()

        # Sensitive raw values MUST NOT be in input_redacted
        assert "192.168.10.25" not in call.input_redacted
        assert "internal.client-example.com" not in call.input_redacted
        assert "admin@client-example.com" not in call.input_redacted

        # Redaction tokens MUST be in input_redacted
        assert "[REDACTED_IP]" in call.input_redacted
        assert "[REDACTED_HOSTNAME]" in call.input_redacted
        assert "[REDACTED_EMAIL]" in call.input_redacted

        # input_hash MUST be exact SHA-256 of input_redacted
        expected_hash = hashlib.sha256(call.input_redacted.encode("utf-8")).hexdigest()
        assert len(call.input_hash) == 64
        assert call.input_hash == expected_hash

    @patch("apps.ai.views.HuggingFaceAIService")
    def test_provider_failure_creates_failed_aicall(self, mock_service_cls):
        """When provider fails during streaming, AICall records succeeded=False and error_message."""
        mock_instance = MagicMock()
        def failing_stream(_msgs):
            yield "Partial text before crash."
            raise RuntimeError("Hugging Face rate limit hit")
        mock_instance.stream.side_effect = failing_stream
        mock_service_cls.return_value = mock_instance

        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/ai/recommendations",
            {"finding_id": self.finding.id},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        _ = b"".join(response.streaming_content)

        call = AICall.objects.get()
        assert call.succeeded is False
        assert "Hugging Face rate limit hit" in call.error_message
        assert call.output == "Partial text before crash."
        assert call.latency_ms is not None

    @patch("apps.ai.views.HuggingFaceAIService")
    def test_no_raw_sensitive_value_is_stored_in_aicall(self, mock_service_cls):
        """Comprehensive verification that neither output nor input contains client PII."""
        mock_instance = MagicMock()
        mock_instance.stream.return_value = iter(["Remediation guidance."])
        mock_service_cls.return_value = mock_instance

        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/ai/recommendations",
            {"finding_id": self.finding.id},
            format="json",
        )
        _ = b"".join(response.streaming_content)

        call = AICall.objects.get()
        all_text = f"{call.input_redacted} {call.output} {call.error_message}"
        assert "192.168.10.25" not in all_text
        assert "internal.client-example.com" not in all_text
        assert "admin@client-example.com" not in all_text
