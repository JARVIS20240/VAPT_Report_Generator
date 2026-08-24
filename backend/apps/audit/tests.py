"""
Unit and API tests for Audit Log Listing Endpoint (Phase 8, Piece 8.4).
"""
from __future__ import annotations

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import Role
from apps.audit.models import AuditLog

User = get_user_model()


class AuditLogAPITests(APITestCase):
    def setUp(self):
        # Users
        self.admin = User.objects.create_user(
            email="admin_audit@example.com",
            password="password123",
            role=Role.ADMIN,
            first_name="Admin",
            last_name="Boss",
        )
        self.lead = User.objects.create_user(
            email="lead_audit@example.com",
            password="password123",
            role=Role.LEAD,
            first_name="Alice",
            last_name="Lead",
        )
        self.analyst = User.objects.create_user(
            email="analyst_audit@example.com",
            password="password123",
            role=Role.ANALYST,
            first_name="Bob",
            last_name="Analyst",
        )
        self.viewer = User.objects.create_user(
            email="viewer_audit@example.com",
            password="password123",
            role=Role.VIEWER,
            first_name="Victor",
            last_name="Viewer",
        )

        # Clear any signal-generated audit logs from user creation to have deterministic test state
        AuditLog.objects.all().delete()

        now = timezone.now()

        # Seed audit entries
        self.log1 = AuditLog.objects.create(
            actor=self.analyst,
            action="create",
            object_type="findings.Finding",
            object_id="101",
            object_repr="SQL Injection",
            before={},
            after={"name": "SQL Injection", "cvss_base": "9.8"},
        )
        # Manually backdate log1 to 5 days ago
        AuditLog.objects.filter(pk=self.log1.pk).update(ts=now - timedelta(days=5))
        self.log1.refresh_from_db()

        self.log2 = AuditLog.objects.create(
            actor=self.lead,
            action="update",
            object_type="reports.Report",
            object_id="201",
            object_repr="Report Alpha",
            before={"status": "draft"},
            after={"status": "preview"},
        )
        # Backdate log2 to 3 days ago
        AuditLog.objects.filter(pk=self.log2.pk).update(ts=now - timedelta(days=3))
        self.log2.refresh_from_db()

        self.log3 = AuditLog.objects.create(
            actor=self.admin,
            action="delete",
            object_type="clients.Project",
            object_id="301",
            object_repr="Old Project",
            before={"name": "Old Project"},
            after={},
        )
        # Backdate log3 to 1 day ago
        AuditLog.objects.filter(pk=self.log3.pk).update(ts=now - timedelta(days=1))
        self.log3.refresh_from_db()

    def test_audit_list_requires_admin(self):
        """Unauthenticated -> 401; Analyst/Lead/Viewer -> 403; Admin -> 200."""
        # Unauthenticated
        res = self.client.get("/api/audit")
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

        # Analyst
        self.client.force_authenticate(user=self.analyst)
        res = self.client.get("/api/audit")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        # Lead
        self.client.force_authenticate(user=self.lead)
        res = self.client.get("/api/audit")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        # Viewer
        self.client.force_authenticate(user=self.viewer)
        res = self.client.get("/api/audit")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        # Admin
        self.client.force_authenticate(user=self.admin)
        res = self.client.get("/api/audit")
        self.assertEqual(res.status_code, status.HTTP_200_OK)

    def test_audit_list_returns_paginated_results(self):
        """Confirm count/next/previous/results shape and field schema."""
        self.client.force_authenticate(user=self.admin)
        res = self.client.get("/api/audit")
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        self.assertIn("count", res.data)
        self.assertIn("next", res.data)
        self.assertIn("previous", res.data)
        self.assertIn("results", res.data)
        self.assertEqual(res.data["count"], 3)
        self.assertEqual(len(res.data["results"]), 3)

        # Verify items are ordered by newest first (log3 -> log2 -> log1)
        item = res.data["results"][0]
        self.assertEqual(item["id"], self.log3.id)
        self.assertEqual(item["actor_id"], self.admin.id)
        self.assertEqual(item["actor_name"], "Admin Boss")
        self.assertEqual(item["action"], "delete")
        self.assertEqual(item["object_type"], "clients.Project")
        self.assertEqual(item["object_id"], "301")
        self.assertEqual(item["object_repr"], "Old Project")
        self.assertEqual(item["before"], {"name": "Old Project"})
        self.assertEqual(item["after"], {})
        self.assertIsNotNone(item["ts"])

    def test_audit_list_filter_by_actor(self):
        """Only entries by the specified actor are returned."""
        self.client.force_authenticate(user=self.admin)
        res = self.client.get(f"/api/audit?actor={self.analyst.id}")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["count"], 1)
        self.assertEqual(res.data["results"][0]["id"], self.log1.id)

    def test_audit_list_filter_by_object_type(self):
        """Only entries matching the object_type are returned (supports substring/case-insensitivity)."""
        self.client.force_authenticate(user=self.admin)
        # Search by exact full name
        res = self.client.get("/api/audit?object_type=reports.Report")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["count"], 1)
        self.assertEqual(res.data["results"][0]["id"], self.log2.id)

        # Search by simple model name (Finding)
        res_sub = self.client.get("/api/audit?object_type=Finding")
        self.assertEqual(res_sub.status_code, status.HTTP_200_OK)
        self.assertEqual(res_sub.data["count"], 1)
        self.assertEqual(res_sub.data["results"][0]["id"], self.log1.id)

    def test_audit_list_filter_by_action(self):
        """Only entries matching the action are returned."""
        self.client.force_authenticate(user=self.admin)
        res = self.client.get("/api/audit?action=update")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["count"], 1)
        self.assertEqual(res.data["results"][0]["id"], self.log2.id)

    def test_audit_list_filter_by_date_range(self):
        """Entries outside date_from/date_to are excluded."""
        now = timezone.now()
        four_days_ago = (now - timedelta(days=4)).date().isoformat()
        two_days_ago = (now - timedelta(days=2)).date().isoformat()

        # Window covers 4 days ago to 2 days ago -> should only match log2 (3 days ago)
        self.client.force_authenticate(user=self.admin)
        res = self.client.get(f"/api/audit?date_from={four_days_ago}&date_to={two_days_ago}")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["count"], 1)
        self.assertEqual(res.data["results"][0]["id"], self.log2.id)

    def test_audit_list_combined_filters(self):
        """actor + object_type together narrow correctly."""
        # Create another finding log by the lead
        extra_log = AuditLog.objects.create(
            actor=self.lead,
            action="create",
            object_type="findings.Finding",
            object_id="102",
            object_repr="XSS",
        )

        self.client.force_authenticate(user=self.admin)
        # Filter for Finding object_type AND lead actor
        res = self.client.get(f"/api/audit?object_type=Finding&actor={self.lead.id}")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["count"], 1)
        self.assertEqual(res.data["results"][0]["id"], extra_log.id)

    def test_audit_list_malformed_date_returns_400(self):
        """A garbage date_from or date_to value returns 400 with a clear validation error."""
        self.client.force_authenticate(user=self.admin)
        res = self.client.get("/api/audit?date_from=not-a-real-date")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("date_from", res.data)

        res_to = self.client.get("/api/audit?date_to=invalid-date")
        self.assertEqual(res_to.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("date_to", res_to.data)

    def test_audit_list_empty_results(self):
        """Filters matching nothing return count=0, results=[], not an error."""
        self.client.force_authenticate(user=self.admin)
        res = self.client.get("/api/audit?object_type=NonExistentModel")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["count"], 0)
        self.assertEqual(res.data["results"], [])
