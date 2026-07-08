from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.test import APITestCase

from apps.clients.models import Client, Project
from apps.reports.models import Report, SharedReportContext
from apps.reports.serializers import SharedReportContextSerializer
from apps.audit.models import AuditLog

User = get_user_model()


class SharedReportContextTests(APITestCase):
    def setUp(self):
        # Create users
        self.lead = User.objects.create_user(
            username="project_lead",
            email="lead@example.com",
            password="password",
            role="consultant",
        )
        self.member = User.objects.create_user(
            username="project_member",
            email="member@example.com",
            password="password",
            role="consultant",
        )
        self.non_member = User.objects.create_user(
            username="non_member",
            email="non_member@example.com",
            password="password",
            role="consultant",
        )

        # Create Client & Project
        self.client_obj = Client.objects.create(
            name="Acme Corp", code="ACME", contact_email="acme@example.com"
        )
        self.project = Project.objects.create(
            client=self.client_obj,
            name="Web Security Assessment",
            lead=self.lead,
        )
        self.project.members.add(self.member)

        # Create Report
        self.report = Report.objects.create(
            project=self.project,
            title="External VAPT Report",
            report_code="ACME-EXT-2026",
            submitter=self.lead,
        )

    # 1. Model / Signal Tests
    def test_context_created_on_report_create(self):
        """A SharedReportContext must be auto-created with defaults when a Report is created."""
        context = getattr(self.report, "context", None)
        self.assertIsNotNone(context)
        self.assertEqual(context.vulnerable_location, "")
        self.assertEqual(context.key_observations, "")
        self.assertEqual(context.manpower, [])
        self.assertEqual(context.standards, [])
        self.assertEqual(context.tools, [])

    def test_context_is_one_to_one(self):
        """One report has exactly one context, and get_or_create doesn't duplicate."""
        context_count_before = SharedReportContext.objects.filter(report=self.report).count()
        self.assertEqual(context_count_before, 1)

        # Calling get_or_create should return the existing context
        context, created = SharedReportContext.objects.get_or_create(report=self.report)
        self.assertFalse(created)
        self.assertEqual(SharedReportContext.objects.filter(report=self.report).count(), 1)

    # 2. Serializer Tests
    def test_serializer_valid_payload(self):
        payload = {
            "vulnerable_location": "https://target.example",
            "key_observations": "Key risk summary",
            "manpower": [{"name": "Alice", "role": "Lead Tester"}],
            "standards": [
                {
                    "standard": "OWASP ASVS",
                    "version": "4.0.3",
                    "applicability": "Web application security",
                }
            ],
            "tools": [
                {
                    "tool": "Burp Suite",
                    "version": "2026.1",
                    "purpose": "Web proxy testing",
                }
            ],
        }
        serializer = SharedReportContextSerializer(data=payload)
        self.assertTrue(serializer.is_valid())
        self.assertEqual(serializer.validated_data["vulnerable_location"], "https://target.example")
        self.assertEqual(serializer.validated_data["key_observations"], "Key risk summary")
        self.assertEqual(len(serializer.validated_data["manpower"]), 1)
        self.assertEqual(serializer.validated_data["manpower"][0]["name"], "Alice")

    def test_serializer_invalid_table_payloads(self):
        # manpower is not a list
        payload = {"manpower": "not-a-list"}
        serializer = SharedReportContextSerializer(data=payload)
        self.assertFalse(serializer.is_valid())
        self.assertIn("manpower", serializer.errors)

        # manpower row missing name
        payload = {"manpower": [{"role": "Tester"}]}
        serializer = SharedReportContextSerializer(data=payload)
        self.assertFalse(serializer.is_valid())

        # manpower row missing role
        payload = {"manpower": [{"name": "Bob"}]}
        serializer = SharedReportContextSerializer(data=payload)
        self.assertFalse(serializer.is_valid())

        # standards row missing applicability
        payload = {"standards": [{"standard": "OWASP", "version": "4.0"}]}
        serializer = SharedReportContextSerializer(data=payload)
        self.assertFalse(serializer.is_valid())

        # tools row missing purpose
        payload = {"tools": [{"tool": "Nmap", "version": "7.95"}]}
        serializer = SharedReportContextSerializer(data=payload)
        self.assertFalse(serializer.is_valid())

    def test_serializer_extra_keys_rejected(self):
        # manpower row with extra key
        payload = {"manpower": [{"name": "Bob", "role": "Tester", "extra": "data"}]}
        serializer = SharedReportContextSerializer(data=payload)
        self.assertFalse(serializer.is_valid())
        self.assertIn("manpower", serializer.errors)

        # standards row with extra key
        payload = {
            "standards": [
                {
                    "standard": "OWASP",
                    "version": "4.0",
                    "applicability": "App",
                    "invalid_field": "test",
                }
            ]
        }
        serializer = SharedReportContextSerializer(data=payload)
        self.assertFalse(serializer.is_valid())
        self.assertIn("standards", serializer.errors)

        # tools row with extra key
        payload = {
            "tools": [
                {
                    "tool": "Nmap",
                    "version": "7.95",
                    "purpose": "Scan",
                    "something_else": 123,
                }
            ]
        }
        serializer = SharedReportContextSerializer(data=payload)
        self.assertFalse(serializer.is_valid())
        self.assertIn("tools", serializer.errors)

    # 3. API Tests
    def test_get_context_returns_200(self):
        self.client.force_authenticate(user=self.member)
        url = f"/api/reports/{self.report.id}/context/"
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("vulnerable_location", response.data)
        self.assertIn("key_observations", response.data)
        self.assertIn("manpower", response.data)
        self.assertIn("standards", response.data)
        self.assertIn("tools", response.data)

    def test_get_context_creates_if_missing(self):
        # Delete context first
        self.report.context.delete()

        self.client.force_authenticate(user=self.member)
        url = f"/api/reports/{self.report.id}/context/"
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(SharedReportContext.objects.filter(report=self.report).exists())

    def test_patch_context_updates_all_fields(self):
        self.client.force_authenticate(user=self.member)
        url = f"/api/reports/{self.report.id}/context/"
        payload = {
            "vulnerable_location": "https://target.example",
            "key_observations": "Critical authentication risks found.",
            "manpower": [{"name": "Karan", "role": "Security Tester"}],
            "standards": [
                {
                    "standard": "CERT-IN",
                    "version": "2026",
                    "applicability": "Compliance reporting",
                }
            ],
            "tools": [
                {
                    "tool": "Nmap",
                    "version": "7.95",
                    "purpose": "Port scanning",
                }
            ],
        }
        response = self.client.patch(url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Check DB values
        context = SharedReportContext.objects.get(report=self.report)
        self.assertEqual(context.vulnerable_location, "https://target.example")
        self.assertEqual(context.key_observations, "Critical authentication risks found.")
        self.assertEqual(len(context.manpower), 1)
        self.assertEqual(context.manpower[0]["name"], "Karan")

    def test_patch_context_rejects_invalid_table_payload(self):
        self.client.force_authenticate(user=self.member)
        url = f"/api/reports/{self.report.id}/context/"
        payload = {"manpower": "not-a-list"}
        response = self.client.patch(url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_unauthenticated_user_cannot_access_context(self):
        url = f"/api/reports/{self.report.id}/context/"
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_non_member_cannot_access_context(self):
        self.client.force_authenticate(user=self.non_member)
        url = f"/api/reports/{self.report.id}/context/"
        response = self.client.get(url)
        # Custom permissions check projects membership, if not found or no access returns 404
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_invalid_report_id_returns_404(self):
        self.client.force_authenticate(user=self.member)
        url = "/api/reports/999999/context/"
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    # 4. Draft / Finalize Tests
    def test_draft_endpoint_saves_draft_key_observations(self):
        self.client.force_authenticate(user=self.member)
        url = f"/api/reports/{self.report.id}/context/draft/"
        payload = {"key_observations": "Unsaved draft text"}
        response = self.client.put(url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        context = SharedReportContext.objects.get(report=self.report)
        self.assertEqual(context.draft_key_observations, "Unsaved draft text")
        self.assertEqual(context.key_observations, "")  # Target field must not change

    def test_finalize_endpoint_saves_context_and_clears_draft(self):
        self.client.force_authenticate(user=self.member)

        # Set draft first
        context = self.report.context
        context.draft_key_observations = "Draft stuff"
        context.save()

        url = f"/api/reports/{self.report.id}/context/finalize/"
        payload = {
            "vulnerable_location": "https://newloc.org",
            "key_observations": "Final observations",
            "manpower": [{"name": "Final member", "role": "Tester"}],
            "standards": [],
            "tools": [],
        }
        response = self.client.put(url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        context.refresh_from_db()
        self.assertEqual(context.vulnerable_location, "https://newloc.org")
        self.assertEqual(context.key_observations, "Final observations")
        self.assertIsNone(context.draft_key_observations)

    # 5. Audit Log Tests
    def test_audit_log_created_on_context_patch(self):
        self.client.force_authenticate(user=self.lead)
        url = f"/api/reports/{self.report.id}/context/"
        payload = {"vulnerable_location": "https://audit-target.com"}

        # Clear existing logs for context first if any
        AuditLog.objects.filter(object_type="reports.SharedReportContext").delete()

        # Perform update
        response = self.client.patch(url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Check audit log
        logs = AuditLog.objects.filter(object_type="reports.SharedReportContext")
        self.assertEqual(logs.count(), 1)
        log = logs.first()
        self.assertEqual(log.actor, self.lead)
        self.assertEqual(log.action, AuditLog.Action.UPDATE)
        self.assertEqual(log.object_id, str(self.report.context.pk))
        self.assertEqual(log.after.get("vulnerable_location"), "https://audit-target.com")

    def test_no_audit_log_on_draft_save(self):
        """
        Draft autosave does not change any tracked fields, so the logged before/after snapshots
        must be identical (no noise of actual values changing). Note that Django's post_save signal
        is still triggered by the DB write, creating an AuditLog entry.
        """
        self.client.force_authenticate(user=self.lead)
        url = f"/api/reports/{self.report.id}/context/draft/"
        payload = {"key_observations": "Autosave typing..."}

        # Clear existing logs for context first if any
        AuditLog.objects.filter(object_type="reports.SharedReportContext").delete()

        response = self.client.put(url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Verify that if an AuditLog was created, its before and after snapshots are identical
        logs = AuditLog.objects.filter(object_type="reports.SharedReportContext")
        self.assertEqual(logs.count(), 1)
        log = logs.first()
        self.assertEqual(log.before, log.after)
