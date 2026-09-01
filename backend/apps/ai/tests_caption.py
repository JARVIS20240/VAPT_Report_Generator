"""Tests for Evidence Screenshot Caption Generation and Quality Validation (Phase 9.5, Piece 9.5.12)."""
from __future__ import annotations

import io
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image
from rest_framework import status
from rest_framework.test import APIClient

from apps.ai.caption import (
    MAX_CAPTION_LENGTH,
    CaptionValidationError,
    generate_image_caption,
    validate_and_clean_caption,
)
from apps.ai.models import AICall
from apps.ai.prompt_loader import render_prompt
from apps.ai.services.base import ChatResponse
from apps.clients.models import Client, Project
from apps.findings.models import Finding, FindingScreenshot
from apps.reports.models import Report, ReportStatus, ReportType

User = get_user_model()


def _create_test_image(width: int = 200, height: int = 150, color: str = "red") -> bytes:
    """Creates a small valid PNG image in-memory."""
    buf = io.BytesIO()
    img = Image.new("RGB", (width, height), color=color)
    img.save(buf, format="PNG")
    return buf.getvalue()


class CaptionValidationUnitTests(TestCase):
    """Unit tests for validate_and_clean_caption constraint validation."""

    def test_caption_is_concise_and_valid(self):
        """TEST 1: Valid concise VAPT caption passes validation and strips whitespace."""
        raw = "   Burp Suite displays a crafted HTTP request containing an XSS payload in the search parameter.   "
        result = validate_and_clean_caption(raw)
        self.assertEqual(
            result,
            "Burp Suite displays a crafted HTTP request containing an XSS payload in the search parameter.",
        )
        self.assertLessEqual(len(result), MAX_CAPTION_LENGTH)

    def test_caption_surrounding_quotes_and_fences_stripped(self):
        """TEST 2: Accidental surrounding quotes or code fences are stripped cleanly."""
        raw_fenced = '```\n"The terminal shows the SQL injection payload reflected in the query response."\n```'
        result = validate_and_clean_caption(raw_fenced)
        self.assertEqual(
            result,
            "The terminal shows the SQL injection payload reflected in the query response.",
        )

    def test_caption_has_no_markdown_heading(self):
        """TEST 3: Markdown headings (#, ##) are strictly rejected."""
        with self.assertRaises(CaptionValidationError) as ctx:
            validate_and_clean_caption("### Evidence Overview\nBurp Suite request with payload.")
        self.assertIn("Markdown headings", str(ctx.exception))

    def test_caption_has_no_bullet_list(self):
        """TEST 4: Bullet lists and numbered lists are strictly rejected."""
        with self.assertRaises(CaptionValidationError) as ctx:
            validate_and_clean_caption("- Request sent to endpoint\n- Response with error")
        self.assertIn("list items", str(ctx.exception))

        with self.assertRaises(CaptionValidationError) as ctx:
            validate_and_clean_caption("1. Burp Suite request\n2. XSS payload")
        self.assertIn("list items", str(ctx.exception))

    def test_caption_has_no_multiple_paragraphs(self):
        """TEST 5: Multi-paragraph output is strictly rejected."""
        raw = "Paragraph 1 describing the request.\n\nParagraph 2 describing the response."
        with self.assertRaises(CaptionValidationError) as ctx:
            validate_and_clean_caption(raw)
        self.assertIn("multiple paragraphs", str(ctx.exception))

    def test_caption_stays_within_300_characters(self):
        """TEST 6: Caption <= 300 characters is accepted."""
        text_250 = "A" * 250
        result = validate_and_clean_caption(text_250)
        self.assertEqual(len(result), 250)

    def test_caption_exceeding_300_chars_rejected_without_blind_slicing(self):
        """TEST 7: Caption > 300 characters raises CaptionValidationError rather than blind truncation."""
        text_350 = "Burp Suite displays a crafted request. " * 10  # > 350 chars
        self.assertGreater(len(text_350), 300)
        with self.assertRaises(CaptionValidationError) as ctx:
            validate_and_clean_caption(text_350)
        self.assertIn("exceeds maximum length of 300", str(ctx.exception))

    def test_empty_or_invalid_caption_is_rejected(self):
        """TEST 8: Empty, whitespace-only, or non-string inputs are rejected."""
        with self.assertRaises(CaptionValidationError):
            validate_and_clean_caption("")

        with self.assertRaises(CaptionValidationError):
            validate_and_clean_caption("   \n\t  ")

        with self.assertRaises(CaptionValidationError):
            validate_and_clean_caption(None)  # type: ignore

    def test_caption_prompt_requires_factual_description(self):
        """TEST 9: Rendered prompt enforces plain text, <= 300 chars, and no hallucinations."""
        prompt = render_prompt("caption", version="v1", context={"context": "SQL Injection in /login"})
        self.assertIn("Return ONLY the caption text", prompt)
        self.assertIn("plain text only", prompt)
        self.assertIn("Do NOT return JSON", prompt)
        self.assertIn("Do NOT return Markdown", prompt)
        self.assertIn("300 characters", prompt)
        self.assertIn("SQL Injection in /login", prompt)


class AIGenerateCaptionEndpointTests(TestCase):
    """API integration tests for POST /api/ai/generate-caption."""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="analyst@example.com",
            email="analyst@example.com",
            password="test-password-123",
        )
        self.other_user = User.objects.create_user(
            username="other@example.com",
            email="other@example.com",
            password="test-password-123",
        )
        self.customer = Client.objects.create(name="Acme Corp", code="ACME")
        self.project = Project.objects.create(
            name="Web VAPT",
            client=self.customer,
            lead=self.user,
        )
        self.project.members.add(self.user)

        self.report = Report.objects.create(
            project=self.project,
            title="Q3 Web Assessment",
            report_code="ACME-2026-01",
            type=ReportType.CERTIN_OLPST,
            submitter=self.user,
            status=ReportStatus.DRAFT,
        )
        self.finding = Finding.objects.create(
            report=self.report,
            name="Reflected XSS in Search Parameter",
            serial_no=1,
            description="The search endpoint reflects unescaped user input.",
        )
        self.url = reverse("ai-generate-caption")
        self.client.force_authenticate(user=self.user)
        self.valid_png = _create_test_image()

    @patch("apps.ai.views.get_ai_service")
    def test_caption_endpoint_accepts_valid_image(self, mock_get_service):
        """TEST 10: Valid multipart image returns 200 with generated caption and ai_call_id."""
        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(
            content="Burp Suite displays the reflected XSS payload in the HTTP response body.",
            model="Qwen/Qwen2.5-VL-7B-Instruct",
            latency_ms=320,
            tokens_in=120,
            tokens_out=25,
        )
        mock_get_service.return_value = mock_service

        upload = SimpleUploadedFile("evidence.png", self.valid_png, content_type="image/png")
        response = self.client.post(
            self.url,
            {"image": upload, "finding_id": self.finding.id},
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(
            data["caption"],
            "Burp Suite displays the reflected XSS payload in the HTTP response body.",
        )
        self.assertIn("ai_call_id", data)
        self.assertIsNotNone(data["ai_call_id"])

    def test_caption_endpoint_rejects_missing_image(self):
        """TEST 11: Missing image field returns 400 Bad Request."""
        response = self.client.post(self.url, {"finding_id": self.finding.id}, format="multipart")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("image", response.json()["detail"].lower())

    def test_caption_endpoint_rejects_invalid_file(self):
        """TEST 12: Corrupt image file returns 400 Bad Request."""
        corrupt_file = SimpleUploadedFile("corrupt.png", b"NOT_A_REAL_IMAGE", content_type="image/png")
        response = self.client.post(self.url, {"image": corrupt_file}, format="multipart")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @patch("apps.ai.views.get_ai_service")
    def test_caption_endpoint_handles_provider_failure(self, mock_get_service):
        """TEST 13: Provider network error returns 502 and records failed AICall."""
        mock_service = MagicMock()
        mock_service.chat.side_effect = RuntimeError("Hugging Face API 500: Gateway Timeout")
        mock_get_service.return_value = mock_service

        upload = SimpleUploadedFile("evidence.png", self.valid_png, content_type="image/png")
        response = self.client.post(
            self.url,
            {"image": upload, "finding_id": self.finding.id},
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_502_BAD_GATEWAY)
        self.assertIn("AI provider error", response.json()["detail"])

        # Succeeded=False AICall recorded
        ai_call = AICall.objects.filter(feature=AICall.Feature.CAPTION, succeeded=False).first()
        self.assertIsNotNone(ai_call)
        self.assertIn("Gateway Timeout", ai_call.error_message)

    @patch("apps.ai.views.get_ai_service")
    def test_caption_endpoint_handles_invalid_ai_response(self, mock_get_service):
        """TEST 14: Model returning bullet points or >300 chars returns 502 and records failed AICall."""
        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(
            content="1. Step one of vulnerability\n2. Step two with payload",
            model="Qwen/Qwen2.5-VL-7B-Instruct",
        )
        mock_get_service.return_value = mock_service

        upload = SimpleUploadedFile("evidence.png", self.valid_png, content_type="image/png")
        response = self.client.post(self.url, {"image": upload}, format="multipart")

        self.assertEqual(response.status_code, status.HTTP_502_BAD_GATEWAY)
        self.assertIn("invalid caption format", response.json()["detail"])

        ai_call = AICall.objects.filter(feature=AICall.Feature.CAPTION, succeeded=False).first()
        self.assertIsNotNone(ai_call)
        self.assertIn("Caption Validation Error", ai_call.error_message)

    @patch("apps.ai.views.get_ai_service")
    def test_caption_endpoint_does_not_create_finding_or_screenshot(self, mock_get_service):
        """TEST 15: Caption generation strictly creates ZERO Finding and ZERO FindingScreenshot rows."""
        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(
            content="Terminal output shows the target IP returning a 200 OK status.",
            model="test-vision",
        )
        mock_get_service.return_value = mock_service

        finding_count_before = Finding.objects.count()
        screenshot_count_before = FindingScreenshot.objects.count()

        upload = SimpleUploadedFile("evidence.png", self.valid_png, content_type="image/png")
        response = self.client.post(
            self.url,
            {"image": upload, "finding_id": self.finding.id},
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(Finding.objects.count(), finding_count_before)
        self.assertEqual(FindingScreenshot.objects.count(), screenshot_count_before)

    @patch("apps.ai.views.get_ai_service")
    def test_caption_aicall_metadata_recorded(self, mock_get_service):
        """TEST 16: Successful caption records AICall with feature=caption, latency, tokens, and redacted prompt hash."""
        mock_service = MagicMock()
        mock_service.chat.return_value = ChatResponse(
            content="Burp Suite request showing modified user parameter.",
            model="Qwen/Qwen2.5-VL-7B-Instruct",
            latency_ms=250,
            tokens_in=85,
            tokens_out=15,
        )
        mock_get_service.return_value = mock_service

        upload = SimpleUploadedFile("evidence.png", self.valid_png, content_type="image/png")
        response = self.client.post(
            self.url,
            {"image": upload, "finding_id": self.finding.id, "context": "User parameter edit"},
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ai_call_id = response.json()["ai_call_id"]
        ai_call = AICall.objects.get(pk=ai_call_id)

        self.assertEqual(ai_call.feature, AICall.Feature.CAPTION)
        self.assertEqual(ai_call.finding, self.finding)
        self.assertEqual(ai_call.output, "Burp Suite request showing modified user parameter.")
        self.assertTrue(ai_call.succeeded)
        self.assertEqual(ai_call.latency_ms, 250)
        self.assertEqual(ai_call.tokens_in, 85)
        self.assertEqual(ai_call.tokens_out, 15)

    def test_caption_requires_authentication(self):
        """TEST 17: Unauthenticated request returns 401 Unauthorized."""
        self.client.logout()
        upload = SimpleUploadedFile("evidence.png", self.valid_png, content_type="image/png")
        response = self.client.post(self.url, {"image": upload}, format="multipart")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_caption_locked_report_returns_409(self):
        """TEST 18: Attempting caption generation on a locked report finding returns 409 Conflict."""
        self.report.status = ReportStatus.FINAL
        self.report.save()

        upload = SimpleUploadedFile("evidence.png", self.valid_png, content_type="image/png")
        response = self.client.post(
            self.url,
            {"image": upload, "finding_id": self.finding.id},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)

    def test_caption_unauthorized_non_member_finding_returns_404(self):
        """TEST 19: Requesting caption for a finding from another project returns 404."""
        self.client.force_authenticate(user=self.other_user)
        upload = SimpleUploadedFile("evidence.png", self.valid_png, content_type="image/png")
        response = self.client.post(
            self.url,
            {"image": upload, "finding_id": self.finding.id},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
