"""API unit tests for AI Assist streaming endpoints (Phase 9, Piece 9.5)."""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.clients.models import Client, Project
from apps.findings.models import Finding
from apps.reports.models import Report, ReportType

User = get_user_model()


class AIAssistAPITests(TestCase):
    """Test suite for /api/ai/* endpoints."""

    def setUp(self):
        self.client = APIClient()

        # Users
        self.user = User.objects.create_user(
            email="analyst@example.com",
            password="password123",
            role=Role.ANALYST,
            first_name="Alice",
            last_name="Analyst",
        )
        self.other_user = User.objects.create_user(
            email="other@example.com",
            password="password123",
            role=Role.ANALYST,
            first_name="Bob",
            last_name="Other",
        )

        # Clients and Projects
        self.client_obj = Client.objects.create(name="Acme Corp", code="ACME")
        self.project = Project.objects.create(
            client=self.client_obj,
            name="Web Security Assessment",
            lead=self.user,
        )

        # Reports
        self.report = Report.objects.create(
            project=self.project,
            title="Q3 VAPT Report",
            report_code="ACME-WEB-2026-01",
            type=ReportType.CERTIN_OLPST,
            submitter=self.user,
        )

        # Findings
        self.finding1 = Finding.objects.create(
            report=self.report,
            name="SQL Injection in Search Form",
            description="The search endpoint concatenates user input into SQL query without validation.",
            vuln_path_port_url="https://app.client-example.com/search",
            vuln_parameter="q",
            cve_id="CVE-2026-12345",
            cwe_ids=["CWE-89"],
            cvss_base=9.8,
            serial_no=1,
        )
        self.finding2 = Finding.objects.create(
            report=self.report,
            name="Broken Authentication",
            description="Allows session hijacking via predictable tokens.",
            cwe_ids=["CWE-287"],
            cvss_base=8.5,
            serial_no=2,
        )

    def test_recommendations_requires_authentication(self):
        """Anonymous request to /api/ai/recommendations returns 401."""
        response = self.client.post("/api/ai/recommendations", {"finding_id": self.finding1.id})
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    @patch("apps.ai.views.HuggingFaceAIService")
    def test_recommendations_streams_real_provider_output(self, mock_service_cls):
        """Verify recommendations streams multiple SSE chunks and terminates with done: true."""
        mock_instance = MagicMock()
        mock_instance.stream.return_value = iter([
            "1. Use parameterized ",
            "queries.\n",
            "2. Validate all ",
            "inputs.",
        ])
        mock_service_cls.return_value = mock_instance

        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/ai/recommendations",
            {"finding_id": self.finding1.id},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        assert response["Content-Type"] == "text/event-stream"

        # Collect streamed SSE content
        content = b"".join(response.streaming_content).decode("utf-8")
        assert "data: {\"text\": \"1. Use parameterized \"}" in content
        assert "data: {\"text\": \"queries.\\n\"}" in content
        assert "data: {\"text\": \"2. Validate all \"}" in content
        assert "data: {\"text\": \"inputs.\"}" in content
        assert "data: {\"done\": true}" in content

    @patch("apps.ai.views.HuggingFaceAIService")
    def test_polish_description_streams_output(self, mock_service_cls):
        """Verify polish-description passes raw_text and streams output."""
        mock_instance = MagicMock()
        mock_instance.stream.return_value = iter(["Polished description text."])
        mock_service_cls.return_value = mock_instance

        self.client.force_authenticate(user=self.user)
        raw_text = "found sql injection in search bar. user input directly concatenated."
        response = self.client.post(
            "/api/ai/polish-description",
            {"finding_id": self.finding1.id, "raw_text": raw_text},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        content = b"".join(response.streaming_content).decode("utf-8")
        assert "data: {\"text\": \"Polished description text.\"}" in content
        assert "data: {\"done\": true}" in content

        # Check prompt sent to mock stream
        call_args = mock_instance.stream.call_args[0][0]
        prompt_sent = call_args[0]["content"]
        assert raw_text in prompt_sent
        assert "SQL Injection in Search Form" in prompt_sent

    @patch("apps.ai.views.HuggingFaceAIService")
    def test_executive_summary_streams_output(self, mock_service_cls):
        """Verify executive summary receives all findings from report and streams output."""
        mock_instance = MagicMock()
        mock_instance.stream.return_value = iter(["Executive summary for Acme Corp assessment."])
        mock_service_cls.return_value = mock_instance

        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/ai/executive-summary",
            {"report_id": self.report.id},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        content = b"".join(response.streaming_content).decode("utf-8")
        assert "Executive summary for Acme Corp" in content
        assert "data: {\"done\": true}" in content

        # Check prompt includes all findings
        call_args = mock_instance.stream.call_args[0][0]
        prompt_sent = call_args[0]["content"]
        assert "SQL Injection in Search Form" in prompt_sent
        assert "Broken Authentication" in prompt_sent
        assert "Acme Corp" in prompt_sent

    def test_unknown_finding_returns_404(self):
        """Non-existent finding_id returns 404."""
        self.client.force_authenticate(user=self.user)
        response = self.client.post("/api/ai/recommendations", {"finding_id": 99999})
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_unknown_report_returns_404(self):
        """Non-existent report_id returns 404."""
        self.client.force_authenticate(user=self.user)
        response = self.client.post("/api/ai/executive-summary", {"report_id": 99999})
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_missing_raw_text_returns_400(self):
        """Missing raw_text on polish-description returns 400."""
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/ai/polish-description",
            {"finding_id": self.finding1.id},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_empty_raw_text_returns_400(self):
        """Empty whitespace raw_text on polish-description returns 400."""
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/ai/polish-description",
            {"finding_id": self.finding1.id, "raw_text": "   "},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @patch("apps.ai.views.HuggingFaceAIService")
    def test_provider_prompt_is_redacted_before_stream(self, mock_service_cls):
        """Sensitive IP, hostname, and email in finding are redacted before reaching provider."""
        mock_instance = MagicMock()
        mock_instance.stream.return_value = iter(["Remediation text."])
        mock_service_cls.return_value = mock_instance

        sensitive_finding = Finding.objects.create(
            report=self.report,
            name="Vulnerable Internal Admin Portal",
            description="Target located at https://192.168.10.25/login on internal host server01.client-example.com with admin contact security@client-example.com.",
            vuln_path_port_url="https://192.168.10.25:8443/admin",
            serial_no=3,
        )

        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/ai/recommendations",
            {"finding_id": sensitive_finding.id},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        _ = b"".join(response.streaming_content)

        # Verify prompt captured by mock
        call_args = mock_instance.stream.call_args[0][0]
        prompt_sent = call_args[0]["content"]

        # Sensitive raw values MUST NOT be present
        assert "192.168.10.25" not in prompt_sent
        assert "server01.client-example.com" not in prompt_sent
        assert "security@client-example.com" not in prompt_sent

        # Redaction tokens MUST be present
        assert "[REDACTED_IP]" in prompt_sent
        assert "[REDACTED_HOSTNAME]" in prompt_sent
        assert "[REDACTED_EMAIL]" in prompt_sent

    @patch("apps.ai.views.HuggingFaceAIService")
    def test_recommendations_uses_v3_prompt(self, mock_service_cls):
        """Verify recommendations template v3 is rendered."""
        mock_instance = MagicMock()
        mock_instance.stream.return_value = iter(["ok"])
        mock_service_cls.return_value = mock_instance

        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/ai/recommendations",
            {"finding_id": self.finding1.id},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        _ = b"".join(response.streaming_content)

        prompt_sent = mock_instance.stream.call_args[0][0][0]["content"]
        assert "competent security engineer would recommend" in prompt_sent

    @patch("apps.ai.views.HuggingFaceAIService")
    def test_polish_uses_v3_prompt(self, mock_service_cls):
        """Verify polish_description template v3 is rendered."""
        mock_instance = MagicMock()
        mock_instance.stream.return_value = iter(["ok"])
        mock_service_cls.return_value = mock_instance

        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/ai/polish-description",
            {"finding_id": self.finding1.id, "raw_text": "notes to polish"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        _ = b"".join(response.streaming_content)

        prompt_sent = mock_instance.stream.call_args[0][0][0]["content"]
        assert "authoritative factual basis" in prompt_sent

    @patch("apps.ai.views.HuggingFaceAIService")
    def test_executive_summary_uses_v1_prompt(self, mock_service_cls):
        """Verify executive_summary template v1 is rendered."""
        mock_instance = MagicMock()
        mock_instance.stream.return_value = iter(["ok"])
        mock_service_cls.return_value = mock_instance

        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/ai/executive-summary",
            {"report_id": self.report.id},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        _ = b"".join(response.streaming_content)

        prompt_sent = mock_instance.stream.call_args[0][0][0]["content"]
        assert "Synthesize the overall security posture and generate a concise, executive-level summary" in prompt_sent

    @patch("apps.ai.views.HuggingFaceAIService")
    def test_provider_failure_returns_clean_error(self, mock_service_cls):
        """Simulate provider exception during streaming and verify clean error emission."""
        mock_instance = MagicMock()
        def failing_stream(_msgs):
            raise RuntimeError("Hugging Face API connection error")
            yield  # pragma: no cover
        mock_instance.stream.side_effect = failing_stream
        mock_service_cls.return_value = mock_instance

        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/ai/recommendations",
            {"finding_id": self.finding1.id},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        content = b"".join(response.streaming_content).decode("utf-8")
        assert "data: {\"error\": \"Hugging Face API connection error\", \"done\": true}" in content

    def test_unauthorized_user_cannot_access_other_project_finding(self):
        """An analyst not in project members gets 404 when requesting AI on finding."""
        self.client.force_authenticate(user=self.other_user)
        response = self.client.post(
            "/api/ai/recommendations",
            {"finding_id": self.finding1.id},
            format="json",
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND

    @patch("apps.ai.views.HuggingFaceAIService")
    def test_suggest_title_success(self, mock_service_cls):
        """Successful suggest-title stream."""
        mock_instance = MagicMock()
        mock_instance.stream.return_value = iter(["SQL Injection ", "in Login Endpoint"])
        mock_instance.default_model = "Qwen/Qwen3-4B-Instruct-2507:nscale"
        mock_service_cls.return_value = mock_instance

        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/ai/suggest-title",
            {"finding_id": self.finding1.id},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        assert response["Content-Type"] == "text/event-stream"
        content = b"".join(response.streaming_content).decode("utf-8")
        assert "data: {\"text\": \"SQL Injection \"}" in content
        assert "data: {\"text\": \"in Login Endpoint\"}" in content
        assert "data: {\"done\": true}" in content

        # Check AICall row
        from apps.ai.models import AICall
        call = AICall.objects.filter(feature=AICall.Feature.SUGGEST_TITLE).first()
        assert call is not None
        assert call.finding == self.finding1
        assert call.output == "SQL Injection in Login Endpoint"
        assert call.succeeded is True
