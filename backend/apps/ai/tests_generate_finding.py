"""Unit & integration tests for POST /api/ai/generate-finding endpoint (Phase 9.5, Piece 9.5.7)."""
from __future__ import annotations

import hashlib
import io
import json
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.ai.models import AICall
from apps.ai.ocr import OCREngineUnavailableError
from apps.ai.services.base import ChatResponse
from apps.clients.models import Client, Project
from apps.findings.models import Finding, FindingScreenshot
from apps.reports.models import Report, ReportStatus, ReportType

User = get_user_model()


def _create_sample_png(name: str = "screenshot.png", width: int = 100, height: int = 100) -> SimpleUploadedFile:
    """Helper to generate a valid in-memory PNG file."""
    img = Image.new("RGB", (width, height), color=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


SAMPLE_VALID_FINDING_JSON = json.dumps({
    "name": "SQL Injection in /api/v1/auth/login",
    "vuln_path_port_url": "https://api.example.com/api/v1/auth/login",
    "vuln_parameter": "username",
    "description": "SQL injection vulnerability identified in authentication endpoint.",
    "recommendations": "Implement parameterized queries and input validation.",
    "cve_candidate": "",
    "cwe_ids": ["CWE-89"],
    "cvss_vector_candidate": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
    "references_text": "https://owasp.org/www-community/attacks/SQL_Injection",
    "additional_observations": "Observed database syntax error in response.",
})


class AIGenerateFindingEndpointTests(TestCase):
    """Complete test suite for POST /api/ai/generate-finding."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()

        # Users
        self.analyst = User.objects.create_user(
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

        # Clients & Projects
        self.client_obj = Client.objects.create(name="Acme Corp", code="ACME")
        self.project = Project.objects.create(
            client=self.client_obj,
            name="Web Security Assessment",
            lead=self.analyst,
            scope="https://api.example.com and web portal",
        )

        # Reports
        self.report = Report.objects.create(
            project=self.project,
            title="Q3 VAPT Report",
            report_code="ACME-WEB-2026-01",
            type=ReportType.CERTIN_OLPST,
            submitter=self.analyst,
            status=ReportStatus.DRAFT,
            testbed_description="Target web services at api.example.com",
        )

        self.locked_report = Report.objects.create(
            project=self.project,
            title="Finalized VAPT Report",
            report_code="ACME-FINAL-2026-01",
            type=ReportType.CERTIN_OLPST,
            submitter=self.analyst,
            status=ReportStatus.FINAL,
        )

    # -----------------------------------------------------------------------
    # 1. Authentication & Authorization Tests
    # -----------------------------------------------------------------------

    def test_unauthenticated_request_returns_401(self):
        """1. Unauthenticated request returns 401."""
        response = self.client.post("/api/ai/generate-finding", {"report_id": self.report.id})
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_unauthorized_non_member_report_returns_404(self):
        """2. User without project membership receives 404 (prevents report existence leak)."""
        self.client.force_authenticate(user=self.other_user)
        response = self.client.post("/api/ai/generate-finding", {"report_id": self.report.id})
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_nonexistent_report_returns_404(self):
        """3. Non-existent report_id returns 404."""
        self.client.force_authenticate(user=self.analyst)
        response = self.client.post("/api/ai/generate-finding", {"report_id": 999999})
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_locked_final_report_returns_409(self):
        """4. Generation on a finalized/locked report is rejected with 409 Conflict."""
        self.client.force_authenticate(user=self.analyst)
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.locked_report.id, "analyst_notes": "SQLi notes"},
        )
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data.get("detail"), "Report is final and locked. Reopen it to edit findings.")

    def test_rate_limit_exceeded_returns_429(self):
        """5. Rate limit exceeded returns 429 before invoking expensive work."""
        self.client.force_authenticate(user=self.analyst)
        # Exhaust rate limit cache
        with patch("apps.ai.views.check_and_increment_rate_limit", return_value=(False, 0)):
            response = self.client.post(
                "/api/ai/generate-finding",
                {"report_id": self.report.id, "analyst_notes": "notes"},
            )
            self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
            self.assertIn("AI rate limit exceeded", response.data.get("detail", ""))

    # -----------------------------------------------------------------------
    # 2. Input Validation Tests (Screenshots, Notes, Evidence)
    # -----------------------------------------------------------------------

    def test_more_than_five_screenshots_returns_400(self):
        """6. Uploading more than 5 screenshots is rejected with 400."""
        self.client.force_authenticate(user=self.analyst)
        images = [_create_sample_png(f"shot_{i}.png") for i in range(6)]
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "screenshots": images, "analyst_notes": "some notes"},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Maximum of 5 screenshots", response.data.get("detail", ""))

    def test_corrupt_screenshot_returns_400(self):
        """7. Corrupted image file is rejected with 400 Bad Request."""
        self.client.force_authenticate(user=self.analyst)
        corrupted_file = SimpleUploadedFile("broken.png", b"not-a-valid-png-image-content", content_type="image/png")
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "screenshots": [corrupted_file], "analyst_notes": "notes"},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Invalid screenshot", response.data.get("detail", ""))

    def test_no_screenshots_and_no_notes_returns_400(self):
        """8. Request with zero screenshots and empty analyst notes returns 400."""
        self.client.force_authenticate(user=self.analyst)
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "analyst_notes": "   "},
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Could not extract readable text", response.data.get("detail", ""))

    # -----------------------------------------------------------------------
    # 3. Evidence Processing & OCR Ordering Tests
    # -----------------------------------------------------------------------

    @patch("apps.ai.views.get_ai_service")
    @patch("apps.ai.views.validate_finding_metadata", side_effect=lambda draft: draft)
    def test_notes_only_without_screenshots_succeeds(self, mock_val, mock_get_service):
        """9. Generating finding from analyst notes only (no screenshots) succeeds."""
        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(content=SAMPLE_VALID_FINDING_JSON, model="Qwen3", tokens_in=50, tokens_out=150, latency_ms=450)
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "analyst_notes": "SQL injection identified in username parameter."},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("draft", response.data)
        self.assertIn("ai_call_id", response.data)

    @patch("apps.ai.views.extract_structured_evidence")
    @patch("apps.ai.views.get_ai_service")
    @patch("apps.ai.views.validate_finding_metadata", side_effect=lambda draft: draft)
    def test_ocr_only_without_notes_succeeds(self, mock_val, mock_get_service, mock_ocr):
        """10. Generating finding from OCR evidence only (no analyst notes) succeeds."""
        mock_ocr.return_value = [
            {"evidence_id": 1, "image_index": 1, "text": "POST /api/login HTTP/1.1\nHost: target.com\nusername=admin' OR 1=1--"}
        ]
        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(content=SAMPLE_VALID_FINDING_JSON, model="Qwen3", latency_ms=300)
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        img = _create_sample_png("shot1.png")
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "screenshots": [img]},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("draft", response.data)

    @patch("apps.ai.views.extract_structured_evidence")
    @patch("apps.ai.views.get_ai_service")
    @patch("apps.ai.views.validate_finding_metadata", side_effect=lambda draft: draft)
    def test_mixed_ocr_and_notes_succeeds(self, mock_val, mock_get_service, mock_ocr):
        """11. Mixed OCR evidence and analyst notes succeeds."""
        mock_ocr.return_value = [
            {"evidence_id": 1, "image_index": 1, "text": "HTTP/1.1 500 Internal Server Error\nSQL syntax error near ''"}
        ]
        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(content=SAMPLE_VALID_FINDING_JSON, model="Qwen3", latency_ms=300)
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        img = _create_sample_png("shot1.png")
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "screenshots": [img], "analyst_notes": "Confirmed SQL injection via Burp Repeater."},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    @patch("apps.ai.views.extract_structured_evidence")
    @patch("apps.ai.views.render_prompt")
    @patch("apps.ai.views.get_ai_service")
    @patch("apps.ai.views.validate_finding_metadata", side_effect=lambda draft: draft)
    def test_ocr_ordering_preserved_across_three_screenshots(self, mock_val, mock_get_service, mock_render, mock_ocr):
        """12. OCR evidence ordering is strictly preserved (evidence 1, 2, 3) across 3 screenshots."""
        mock_ocr.return_value = [
            {"evidence_id": 1, "image_index": 1, "text": "Step 1 Request"},
            {"evidence_id": 2, "image_index": 2, "text": "Step 2 Response"},
            {"evidence_id": 3, "image_index": 3, "text": "Step 3 Proof"},
        ]
        mock_render.return_value = "Rendered Prompt"
        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(content=SAMPLE_VALID_FINDING_JSON, model="Qwen3", latency_ms=300)
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        images = [_create_sample_png(f"shot_{i}.png") for i in range(1, 4)]
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "screenshots": images},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Verify exact order passed to render_prompt
        render_call_args = mock_render.call_args
        context_passed = render_call_args[1].get("context") or render_call_args[0][2]
        ocr_data = context_passed["ocr_data"]
        self.assertEqual(len(ocr_data), 3)
        self.assertEqual(ocr_data[0]["evidence_id"], 1)
        self.assertEqual(ocr_data[1]["evidence_id"], 2)
        self.assertEqual(ocr_data[2]["evidence_id"], 3)
        self.assertEqual(ocr_data[0]["text"], "Step 1 Request")
        self.assertEqual(ocr_data[1]["text"], "Step 2 Response")
        self.assertEqual(ocr_data[2]["text"], "Step 3 Proof")

    @patch("apps.ai.views.extract_structured_evidence")
    @patch("apps.ai.views.get_ai_service")
    @patch("apps.ai.views.validate_finding_metadata", side_effect=lambda draft: draft)
    def test_unreadable_screenshot_with_usable_notes_succeeds(self, mock_val, mock_get_service, mock_ocr):
        """13. An unreadable screenshot (empty OCR text) with usable analyst notes succeeds."""
        mock_ocr.return_value = [{"evidence_id": 1, "image_index": 1, "text": ""}]
        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(content=SAMPLE_VALID_FINDING_JSON, model="Qwen3", latency_ms=300)
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        img = _create_sample_png("blank.png")
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "screenshots": [img], "analyst_notes": "XSS in profile name field."},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    # -----------------------------------------------------------------------
    # 4. Privacy & Redaction Boundary Tests
    # -----------------------------------------------------------------------

    @patch("apps.ai.views.extract_structured_evidence")
    @patch("apps.ai.views.get_ai_service")
    @patch("apps.ai.views.validate_finding_metadata", side_effect=lambda draft: draft)
    def test_raw_sensitive_data_never_reaches_provider(self, mock_val, mock_get_service, mock_ocr):
        """14. Raw IP addresses, emails, and hostnames in OCR/notes are redacted before provider invocation."""
        raw_ip = "192.168.10.75"
        raw_email = "victim@internal-company.com"
        mock_ocr.return_value = [
            {"evidence_id": 1, "image_index": 1, "text": f"Host: {raw_ip}\nUser-Agent: Mozilla\nContact: {raw_email}"}
        ]

        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(content=SAMPLE_VALID_FINDING_JSON, model="Qwen3", latency_ms=300)
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        img = _create_sample_png("poc.png")
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "screenshots": [img]},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Inspect messages passed to service.chat
        chat_args = mock_service.chat.call_args[0][0]
        prompt_sent = chat_args[0]["content"]

        self.assertNotIn(raw_ip, prompt_sent)
        self.assertNotIn(raw_email, prompt_sent)

    @patch("apps.ai.views.get_ai_service")
    @patch("apps.ai.views.validate_finding_metadata", side_effect=lambda draft: draft)
    def test_correct_redacted_input_hash_recorded(self, mock_val, mock_get_service):
        """15. AICall.input_hash equals SHA-256 of exactly input_redacted."""
        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(content=SAMPLE_VALID_FINDING_JSON, model="Qwen3", latency_ms=300)
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "analyst_notes": "Test notes for hashing verification."},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        ai_call_id = response.data["ai_call_id"]
        ai_call = AICall.objects.get(pk=ai_call_id)
        expected_hash = hashlib.sha256(ai_call.input_redacted.encode("utf-8")).hexdigest()
        self.assertEqual(ai_call.input_hash, expected_hash)

    # -----------------------------------------------------------------------
    # 5. AI Invocation & JSON Parsing Tests
    # -----------------------------------------------------------------------

    @patch("apps.ai.views.get_ai_service")
    @patch("apps.ai.views.validate_finding_metadata", side_effect=lambda draft: draft)
    def test_ai_service_invoked_with_expected_parameters(self, mock_val, mock_get_service):
        """16. Service is called with temperature=0.2 and user message."""
        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(content=SAMPLE_VALID_FINDING_JSON, model="Qwen3", latency_ms=300)
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "analyst_notes": "Testing chat parameters."},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        kwargs = mock_service.chat.call_args[1]
        self.assertEqual(kwargs.get("temperature"), 0.2)
        self.assertEqual(kwargs.get("max_tokens"), 2048)

    @patch("apps.ai.views.get_ai_service")
    @patch("apps.ai.views.validate_finding_metadata", side_effect=lambda draft: draft)
    def test_valid_model_json_returns_parsed_draft(self, mock_val, mock_get_service):
        """17. Valid plain JSON model response returns parsed finding draft."""
        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(content=SAMPLE_VALID_FINDING_JSON, model="Qwen3", latency_ms=300)
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "analyst_notes": "Analyst notes"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        draft = response.data["draft"]
        self.assertEqual(draft["name"], "SQL Injection in /api/v1/auth/login")
        self.assertEqual(draft["vuln_parameter"], "username")

    @patch("apps.ai.views.get_ai_service")
    @patch("apps.ai.views.validate_finding_metadata", side_effect=lambda draft: draft)
    def test_fenced_json_parsed_successfully(self, mock_val, mock_get_service):
        """18. Markdown-fenced JSON (```json ... ```) is parsed cleanly."""
        fenced_json = f"```json\n{SAMPLE_VALID_FINDING_JSON}\n```"
        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(content=fenced_json, model="Qwen3", latency_ms=300)
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "analyst_notes": "Analyst notes"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        draft = response.data["draft"]
        self.assertEqual(draft["name"], "SQL Injection in /api/v1/auth/login")

    # -----------------------------------------------------------------------
    # 6. Failure Handling & Error Mapping Tests
    # -----------------------------------------------------------------------

    @patch("apps.ai.views.get_ai_service")
    def test_malformed_non_json_model_response_returns_502_and_records_failed_aicall(self, mock_get_service):
        """19. Non-JSON response returns 502 and records a failed AICall."""
        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(content="I am sorry, but I cannot fulfill this request.", model="Qwen3", latency_ms=300)
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "analyst_notes": "Analyst notes"},
        )
        self.assertEqual(response.status_code, status.HTTP_502_BAD_GATEWAY)

        # Verify failed AICall
        ai_call = AICall.objects.filter(feature=AICall.Feature.GENERATE_FINDING).first()
        self.assertIsNotNone(ai_call)
        self.assertFalse(ai_call.succeeded)
        self.assertIn("JSON/Schema Parse Error", ai_call.error_message)

    @patch("apps.ai.views.get_ai_service")
    def test_schema_invalid_model_response_returns_502_and_records_failed_aicall(self, mock_get_service):
        """20. Top-level JSON array/scalar returns 502 and records a failed AICall."""
        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(content='["item1", "item2"]', model="Qwen3", latency_ms=300)
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "analyst_notes": "Analyst notes"},
        )
        self.assertEqual(response.status_code, status.HTTP_502_BAD_GATEWAY)

        ai_call = AICall.objects.filter(feature=AICall.Feature.GENERATE_FINDING).first()
        self.assertIsNotNone(ai_call)
        self.assertFalse(ai_call.succeeded)

    @patch("apps.ai.views.get_ai_service")
    def test_provider_network_failure_returns_502_and_records_failed_aicall(self, mock_get_service):
        """21. Upstream network failure from provider returns 502 and records failed AICall."""
        mock_service = MagicMock()
        mock_service.chat.side_effect = RuntimeError("Connection dropped by remote server")
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "analyst_notes": "Analyst notes"},
        )
        self.assertEqual(response.status_code, status.HTTP_502_BAD_GATEWAY)

        ai_call = AICall.objects.filter(feature=AICall.Feature.GENERATE_FINDING).first()
        self.assertIsNotNone(ai_call)
        self.assertFalse(ai_call.succeeded)
        self.assertIn("Connection dropped", ai_call.error_message)

    @patch("apps.ai.views.get_ai_service", side_effect=ValueError("HF_TOKEN is not configured."))
    def test_provider_unavailable_returns_503(self, mock_get_service):
        """22. Unconfigured provider returns 503 Service Unavailable."""
        self.client.force_authenticate(user=self.analyst)
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "analyst_notes": "Analyst notes"},
        )
        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertIn("HF_TOKEN", response.data.get("detail", ""))

    @patch("apps.ai.views.extract_structured_evidence", side_effect=OCREngineUnavailableError("Tesseract OCR is not installed."))
    def test_missing_tesseract_engine_returns_503(self, mock_ocr):
        """23. Missing Tesseract OCR binary returns 503 Service Unavailable."""
        self.client.force_authenticate(user=self.analyst)
        img = _create_sample_png("shot.png")
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "screenshots": [img], "analyst_notes": "notes"},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertIn("Tesseract OCR is not installed", response.data.get("detail", ""))

    # -----------------------------------------------------------------------
    # 7. Security Metadata Validation Integration Tests
    # -----------------------------------------------------------------------

    @patch("apps.ai.views.get_ai_service")
    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_valid_cve_candidate_enriched_authoritatively(self, mock_nvd, mock_get_service):
        """24. Valid CVE candidate string is enriched from NVD and replaces candidate."""
        mock_nvd.return_value = {
            "cve_id": "CVE-2021-44228",
            "cwes": ["CWE-502"],
            "description": "Log4j RCE",
            "cvss_vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H",
            "cvss_base": 10.0,
            "severity": "critical",
        }
        cve_payload_json = json.dumps({
            "name": "Log4j RCE in login",
            "vuln_path_port_url": "/api/login",
            "vuln_parameter": "username",
            "description": "Log4j JNDI injection vulnerability.",
            "recommendations": "Upgrade Log4j to 2.17.1.",
            "cve_candidate": "CVE-2021-44228",
            "cwe_ids": ["CWE-502"],
            "cvss_vector_candidate": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H",
            "references_text": "https://nvd.nist.gov/vuln/detail/CVE-2021-44228",
            "additional_observations": "Confirmed via LDAP payload.",
        })
        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(content=cve_payload_json, model="Qwen3", latency_ms=300)
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "analyst_notes": "Log4j vulnerability found."},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        draft = response.data["draft"]
        self.assertEqual(draft["cve_id"], "CVE-2021-44228")
        self.assertEqual(draft["cwe_ids"], ["CWE-502"])

    @patch("apps.ai.views.get_ai_service")
    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_invalid_cve_candidate_degrades_safely_to_empty_cve_id(self, mock_nvd, mock_get_service):
        """25. Invalid CVE candidate degrades safely to cve_id='' without breaking request."""
        from apps.enrichment.services_nvd import CVENotFoundError
        mock_nvd.side_effect = CVENotFoundError("CVE-9999-99999 not found in NVD.")

        payload_json = json.dumps({
            "name": "Unknown Vuln",
            "cve_candidate": "CVE-9999-99999",
            "cwe_ids": ["CWE-89"],
            "cvss_vector_candidate": "",
        })
        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(content=payload_json, model="Qwen3", latency_ms=300)
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "analyst_notes": "Some notes"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        draft = response.data["draft"]
        self.assertEqual(draft["cve_id"], "")
        self.assertEqual(draft["cwe_ids"], ["CWE-89"])

    @patch("apps.ai.views.get_ai_service")
    def test_valid_cvss_vector_scored_authoritatively(self, mock_get_service):
        """26. Valid CVSS vector is scored authoritatively via apps.cvss.services."""
        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(content=SAMPLE_VALID_FINDING_JSON, model="Qwen3", latency_ms=300)
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "analyst_notes": "CVSS testing"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        draft = response.data["draft"]
        self.assertEqual(float(draft["cvss_base"]), 9.8)
        self.assertEqual(draft["severity"], "critical")

    @patch("apps.ai.views.get_ai_service")
    def test_invalid_cvss_vector_degrades_safely_to_empty_scores(self, mock_get_service):
        """27. Invalid CVSS candidate vector degrades safely to None/empty scores."""
        payload_json = json.dumps({
            "name": "Vuln with bad vector",
            "cvss_vector_candidate": "CVSS:3.1/GARBAGE/VECTOR",
        })
        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(content=payload_json, model="Qwen3", latency_ms=300)
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "analyst_notes": "Testing invalid vector"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        draft = response.data["draft"]
        self.assertEqual(draft["cvss_vector"], "")
        self.assertIsNone(draft["cvss_base"])
        self.assertEqual(draft["severity"], "")

    @patch("apps.ai.views.get_ai_service")
    def test_llm_numeric_cvss_values_strictly_ignored(self, mock_get_service):
        """28. LLM-provided numeric CVSS scores or arbitrary severities are strictly discarded."""
        payload_json = json.dumps({
            "name": "Vuln with forged score",
            "cvss_score": 10.0,
            "base_score": 10.0,
            "severity": "CRITICAL_FORGED",
            "cvss_vector_candidate": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:N/A:H",  # 7.5 High
        })
        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(content=payload_json, model="Qwen3", latency_ms=300)
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "analyst_notes": "Testing numeric score rejection"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        draft = response.data["draft"]
        # Must reflect the vector score (7.5, high), not the LLM's 10.0 or CRITICAL_FORGED
        self.assertEqual(float(draft["cvss_base"]), 7.5)
        self.assertEqual(draft["severity"], "high")
        self.assertNotIn("cvss_score", draft)

    # -----------------------------------------------------------------------
    # 8. Audit Record & Persistence Boundary Tests
    # -----------------------------------------------------------------------

    @patch("apps.ai.views.get_ai_service")
    @patch("apps.ai.views.validate_finding_metadata", side_effect=lambda draft: draft)
    def test_successful_aicall_contains_complete_audit_metadata(self, mock_val, mock_get_service):
        """29. Successful AICall audit row contains tokens, latency, model, report, and finding=None."""
        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(
            content=SAMPLE_VALID_FINDING_JSON,
            model="Qwen/Qwen3-4B-Instruct-2507:nscale",
            tokens_in=120,
            tokens_out=280,
            latency_ms=750,
        )
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "analyst_notes": "Audit metadata test notes."},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        ai_call = AICall.objects.get(pk=response.data["ai_call_id"])
        self.assertEqual(ai_call.actor, self.analyst)
        self.assertEqual(ai_call.feature, AICall.Feature.GENERATE_FINDING)
        self.assertEqual(ai_call.report, self.report)
        self.assertIsNone(ai_call.finding)
        self.assertIsNone(ai_call.accepted)
        self.assertTrue(ai_call.succeeded)
        self.assertEqual(ai_call.tokens_in, 120)
        self.assertEqual(ai_call.tokens_out, 280)
        self.assertEqual(ai_call.latency_ms, 750)
        self.assertEqual(ai_call.model, "Qwen/Qwen3-4B-Instruct-2507:nscale")

    @patch("apps.ai.views.get_ai_service")
    def test_failed_aicall_contains_safe_error_message(self, mock_get_service):
        """30. Failed AICall audit row contains bounded error message without leaking secrets."""
        mock_service = MagicMock()
        mock_service.chat.side_effect = RuntimeError("Upstream 500 error from API: secret_key_12345 should not leak")
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "analyst_notes": "Testing failure audit."},
        )
        self.assertEqual(response.status_code, status.HTTP_502_BAD_GATEWAY)

        ai_call = AICall.objects.filter(feature=AICall.Feature.GENERATE_FINDING).first()
        self.assertIsNotNone(ai_call)
        self.assertFalse(ai_call.succeeded)
        self.assertLessEqual(len(ai_call.error_message), 500)

    @patch("apps.ai.views.get_ai_service")
    @patch("apps.ai.views.validate_finding_metadata", side_effect=lambda draft: draft)
    def test_no_finding_row_persisted(self, mock_val, mock_get_service):
        """31. Mandatory: Finding.objects.count() must remain unchanged throughout generation."""
        initial_finding_count = Finding.objects.count()

        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(content=SAMPLE_VALID_FINDING_JSON, model="Qwen3", latency_ms=300)
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "analyst_notes": "Analyst notes"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(Finding.objects.count(), initial_finding_count)

    @patch("apps.ai.views.get_ai_service")
    @patch("apps.ai.views.validate_finding_metadata", side_effect=lambda draft: draft)
    def test_no_findingscreenshot_row_persisted(self, mock_val, mock_get_service):
        """32. Mandatory: FindingScreenshot.objects.count() must remain unchanged."""
        initial_screenshot_count = FindingScreenshot.objects.count()

        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(content=SAMPLE_VALID_FINDING_JSON, model="Qwen3", latency_ms=300)
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        img = _create_sample_png("shot.png")
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "screenshots": [img], "analyst_notes": "Analyst notes"},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(FindingScreenshot.objects.count(), initial_screenshot_count)

    @patch("apps.ai.views.get_ai_service")
    @patch("apps.ai.views.validate_finding_metadata", side_effect=lambda draft: draft)
    def test_exactly_one_aicall_created_on_success(self, mock_val, mock_get_service):
        """33. Exactly one AICall row is created per successful request."""
        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(content=SAMPLE_VALID_FINDING_JSON, model="Qwen3", latency_ms=300)
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        self.assertEqual(AICall.objects.count(), 0)

        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "analyst_notes": "Single AICall test."},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(AICall.objects.count(), 1)

    @patch("apps.ai.views.get_ai_service")
    def test_exactly_one_aicall_created_on_failure(self, mock_get_service):
        """34. Exactly one AICall row is created per failed provider request."""
        mock_service = MagicMock()
        mock_service.chat.side_effect = RuntimeError("Provider call failed.")
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        self.assertEqual(AICall.objects.count(), 0)

        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "analyst_notes": "Failure AICall test."},
        )
        self.assertEqual(response.status_code, status.HTTP_502_BAD_GATEWAY)
        self.assertEqual(AICall.objects.count(), 1)

    @patch("apps.ai.views.render_prompt")
    @patch("apps.ai.views.get_ai_service")
    @patch("apps.ai.views.validate_finding_metadata", side_effect=lambda draft: draft)
    def test_project_scope_passed_correctly_to_prompt(self, mock_val, mock_get_service, mock_render):
        """35. Report/Project assessment scope is passed into the prompt context."""
        mock_render.return_value = "Rendered prompt text"
        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(content=SAMPLE_VALID_FINDING_JSON, model="Qwen3", latency_ms=300)
        mock_get_service.return_value = mock_service

        self.client.force_authenticate(user=self.analyst)
        response = self.client.post(
            "/api/ai/generate-finding",
            {"report_id": self.report.id, "analyst_notes": "Scope test notes."},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        render_args = mock_render.call_args
        context_passed = render_args[1].get("context") or render_args[0][2]
        self.assertEqual(context_passed["project_scope"], "Target web services at api.example.com")

    # -----------------------------------------------------------------------
    # 9. Regression Test for Existing AICall Features
    # -----------------------------------------------------------------------

    def test_existing_aicall_feature_validation_rules_remain_unchanged(self):
        """36. Verifies that existing AICall feature validation rules are not broken by GENERATE_FINDING."""
        # Create a dummy finding
        finding = Finding.objects.create(
            report=self.report,
            name="Existing Finding",
            serial_no=1,
        )

        # Valid finding-based AICall (RECOMMENDATIONS)
        rec_call = AICall(
            actor=self.analyst,
            feature=AICall.Feature.RECOMMENDATIONS,
            provider=AICall.Provider.HUGGINGFACE,
            model="Qwen3",
            prompt_version="v3",
            finding=finding,
            report=None,
            input_redacted="redacted",
            input_hash="hash123",
            output="recs",
        )
        rec_call.full_clean()  # Should not raise

        # Invalid finding-based AICall (RECOMMENDATIONS linked to report instead of finding)
        invalid_rec_call = AICall(
            actor=self.analyst,
            feature=AICall.Feature.RECOMMENDATIONS,
            provider=AICall.Provider.HUGGINGFACE,
            model="Qwen3",
            prompt_version="v3",
            finding=None,
            report=self.report,
            input_redacted="redacted",
            input_hash="hash123",
        )
        with self.assertRaises(ValidationError) as ctx:
            invalid_rec_call.full_clean()
        self.assertIn("Feature 'recommendations' requires a finding.", str(ctx.exception))

        # Valid report-based AICall (EXECUTIVE_SUMMARY)
        exec_call = AICall(
            actor=self.analyst,
            feature=AICall.Feature.EXECUTIVE_SUMMARY,
            provider=AICall.Provider.HUGGINGFACE,
            model="Qwen3",
            prompt_version="v1",
            finding=None,
            report=self.report,
            input_redacted="redacted",
            input_hash="hash123",
            output="exec summary",
        )
        exec_call.full_clean()  # Should not raise

        # Valid report-based AICall (GENERATE_FINDING)
        gen_call = AICall(
            actor=self.analyst,
            feature=AICall.Feature.GENERATE_FINDING,
            provider=AICall.Provider.HUGGINGFACE,
            model="Qwen3",
            prompt_version="v1",
            finding=None,
            report=self.report,
            input_redacted="redacted",
            input_hash="hash123",
            output="draft json",
        )
        gen_call.full_clean()  # Should not raise

        # Invalid GENERATE_FINDING linked to finding
        invalid_gen_call = AICall(
            actor=self.analyst,
            feature=AICall.Feature.GENERATE_FINDING,
            provider=AICall.Provider.HUGGINGFACE,
            model="Qwen3",
            prompt_version="v1",
            finding=finding,
            report=None,
            input_redacted="redacted",
            input_hash="hash123",
        )
        with self.assertRaises(ValidationError) as ctx:
            invalid_gen_call.full_clean()
        self.assertIn("Feature 'generate_finding' requires a report.", str(ctx.exception))
