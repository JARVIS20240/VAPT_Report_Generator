"""Model-level unit tests for AICall (Phase 9, Piece 9.1)."""
from __future__ import annotations

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import Role
from apps.ai.models import AICall
from apps.clients.models import Client, Project
from apps.findings.models import Finding
from apps.reports.models import Report, ReportType

User = get_user_model()


class AICallModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="analyst_ai@example.com",
            password="password123",
            role=Role.ANALYST,
        )
        self.client_obj = Client.objects.create(name="Acme Corp", code="ACME")
        self.project = Project.objects.create(
            client=self.client_obj,
            name="Web Assessment",
            lead=self.user,
        )
        self.report = Report.objects.create(
            project=self.project,
            title="Q3 Security Report",
            report_code="ACME-2026-Q3",
            type=ReportType.CERTIN_OLPST,
            submitter=self.user,
        )
        self.finding = Finding.objects.create(
            report=self.report,
            name="SQL Injection in Login Form",
            serial_no=1,
        )

    def test_aicall_creation_with_finding(self):
        """Create an AICall with feature=recommendations and a finding set, no report — succeeds."""
        call = AICall.objects.create(
            actor=self.user,
            feature=AICall.Feature.RECOMMENDATIONS,
            provider=AICall.Provider.HUGGINGFACE,
            model="Qwen/Qwen3-4B-Instruct-2507:nscale",
            prompt_version="v1",
            finding=self.finding,
            input_hash="a" * 64,
            input_redacted="Redacted prompt content",
            output="Sanitize all inputs.",
            latency_ms=450,
        )
        self.assertIsNotNone(call.pk)
        self.assertEqual(call.finding, self.finding)
        self.assertIsNone(call.report)
        self.assertEqual(call.feature, AICall.Feature.RECOMMENDATIONS)
        self.assertTrue(call.succeeded)

    def test_aicall_creation_with_report(self):
        """Create an AICall with feature=executive_summary, report set, no finding — succeeds."""
        call = AICall.objects.create(
            actor=self.user,
            feature=AICall.Feature.EXECUTIVE_SUMMARY,
            provider=AICall.Provider.CLAUDE,
            model="claude-3-7-sonnet-20250219",
            prompt_version="v1",
            report=self.report,
            input_hash="b" * 64,
            input_redacted="Executive summary prompt",
            output="Overall security posture is strong.",
            latency_ms=1200,
        )
        self.assertIsNotNone(call.pk)
        self.assertEqual(call.report, self.report)
        self.assertIsNone(call.finding)
        self.assertEqual(call.feature, AICall.Feature.EXECUTIVE_SUMMARY)

    def test_aicall_clean_rejects_both_finding_and_report_set(self):
        """Validation error if both finding and report are set."""
        call = AICall(
            actor=self.user,
            feature=AICall.Feature.RECOMMENDATIONS,
            provider=AICall.Provider.GEMINI,
            model="gemini-2.5-flash",
            prompt_version="v1",
            finding=self.finding,
            report=self.report,
            input_hash="c" * 64,
            input_redacted="Prompt",
        )
        with self.assertRaises(ValidationError):
            call.clean()

    def test_aicall_clean_rejects_neither_set(self):
        """Validation error if neither finding nor report is set."""
        call = AICall(
            actor=self.user,
            feature=AICall.Feature.RECOMMENDATIONS,
            provider=AICall.Provider.HUGGINGFACE,
            model="test-model",
            prompt_version="v1",
            finding=None,
            report=None,
            input_hash="d" * 64,
            input_redacted="Prompt",
        )
        with self.assertRaises(ValidationError):
            call.clean()

    def test_aicall_default_accepted_is_null(self):
        """A freshly created AICall has accepted=None (not yet decided), not False."""
        call = AICall.objects.create(
            actor=self.user,
            feature=AICall.Feature.POLISH_DESCRIPTION,
            provider=AICall.Provider.HUGGINGFACE,
            model="Qwen/Qwen3-4B-Instruct-2507:nscale",
            prompt_version="v1",
            finding=self.finding,
            input_hash="e" * 64,
            input_redacted="Polish description prompt",
        )
        self.assertIsNone(call.accepted)

    def test_aicall_ordering_newest_first(self):
        """Confirm Meta.ordering works (newest first)."""
        now = timezone.now()
        call1 = AICall.objects.create(
            actor=self.user,
            feature=AICall.Feature.RECOMMENDATIONS,
            provider=AICall.Provider.HUGGINGFACE,
            model="model-1",
            prompt_version="v1",
            finding=self.finding,
            input_hash="1" * 64,
            input_redacted="Prompt 1",
        )
        call2 = AICall.objects.create(
            actor=self.user,
            feature=AICall.Feature.RECOMMENDATIONS,
            provider=AICall.Provider.HUGGINGFACE,
            model="model-2",
            prompt_version="v1",
            finding=self.finding,
            input_hash="2" * 64,
            input_redacted="Prompt 2",
        )
        # Update ts manually to ensure deterministic ordering
        AICall.objects.filter(pk=call1.pk).update(ts=now - timedelta(minutes=10))
        AICall.objects.filter(pk=call2.pk).update(ts=now)

        ordered_calls = list(AICall.objects.all())
        self.assertEqual(ordered_calls[0].pk, call2.pk)
        self.assertEqual(ordered_calls[1].pk, call1.pk)
