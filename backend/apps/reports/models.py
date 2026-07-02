"""Report — the deliverable doc draft owned by a Project."""
from __future__ import annotations

from django.conf import settings
from django.db import models


class ReportType(models.TextChoices):
    CERTIN_OLPST = "certin_olpst", "CERT-IN OLPST"
    GENERIC = "generic", "Generic"


class ReportStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    PREVIEW = "preview", "Preview"
    FINAL = "final", "Final"


class Report(models.Model):
    project = models.ForeignKey(
        "clients.Project",
        on_delete=models.CASCADE,
        related_name="reports",
    )
    title = models.CharField(max_length=255)
    report_code = models.CharField(
        max_length=64,
        unique=True,
        help_text="Engagement code, e.g. ACME-WEBAPP-2026-Q2",
    )
    type = models.CharField(
        max_length=20, choices=ReportType.choices, default=ReportType.CERTIN_OLPST
    )

    submitter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="submitted_reports",
    )
    submitted_on = models.DateField(null=True, blank=True)
    test_start = models.DateField(null=True, blank=True)
    test_end = models.DateField(null=True, blank=True)

    testbed_description = models.TextField(blank=True)
    contact_person = models.CharField(max_length=200, blank=True)

    status = models.CharField(
        max_length=10, choices=ReportStatus.choices, default=ReportStatus.DRAFT
    )

    # Forward reference — the actual model is created in Phase 7.
    template = models.ForeignKey(
        "templates_admin.ReportTemplate",
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="reports",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["project", "status"])]

    def __str__(self) -> str:
        return f"{self.report_code} — {self.title}"

    @property
    def is_locked(self) -> bool:
        return self.status == ReportStatus.FINAL


class SharedReportContext(models.Model):
    report = models.OneToOneField(Report, on_delete=models.CASCADE, related_name="context")

    vulnerable_location = models.TextField(blank=True, default="")
    key_observations = models.TextField(blank=True, default="")
    draft_key_observations = models.TextField(blank=True, null=True)

    manpower = models.JSONField(default=list)
    standards = models.JSONField(default=list)
    tools = models.JSONField(default=list)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Context for {self.report}"

