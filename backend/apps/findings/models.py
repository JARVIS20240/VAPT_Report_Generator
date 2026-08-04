"""Finding + FindingScreenshot — the per-vulnerability records under a Report."""
from __future__ import annotations

from decimal import Decimal

from django.contrib.postgres.fields import ArrayField
from django.db import models


class Severity(models.TextChoices):
    INFO = "info", "Info"
    LOW = "low", "Low"
    MEDIUM = "medium", "Medium"
    HIGH = "high", "High"
    CRITICAL = "critical", "Critical"


def derive_severity(score) -> str:
    """CVSS v3.1 base-score → severity bucket. None → Info."""
    if score is None:
        return Severity.INFO
    s = float(score)
    if s == 0.0:
        return Severity.INFO
    if s < 4.0:
        return Severity.LOW
    if s < 7.0:
        return Severity.MEDIUM
    if s < 9.0:
        return Severity.HIGH
    return Severity.CRITICAL


def screenshot_path(instance, filename: str) -> str:
    return f"finding_screenshots/{instance.finding_id}/{filename}"


class Finding(models.Model):
    report = models.ForeignKey(
        "reports.Report", on_delete=models.CASCADE, related_name="findings"
    )
    serial_no = models.PositiveIntegerField(default=0)
    name = models.CharField(max_length=255)

    # Severity bucket: derived from CVSS unless override is set.
    severity_override = models.CharField(
        max_length=10, choices=Severity.choices, blank=True
    )

    vuln_path_port_url = models.TextField(blank=True)
    vuln_parameter = models.CharField(max_length=255, blank=True)

    description = models.TextField(blank=True)
    recommendations = models.TextField(blank=True)
    references_text = models.TextField(blank=True)
    additional_observations = models.TextField(blank=True)

    cve_id = models.CharField(max_length=32, blank=True)
    cwe_ids = ArrayField(
        models.CharField(max_length=16), default=list, blank=True,
    )

    cvss_vector = models.CharField(max_length=200, blank=True)
    cvss_base = models.DecimalField(
        max_digits=3, decimal_places=1, null=True, blank=True,
    )
    cvss_temporal = models.DecimalField(
        max_digits=3, decimal_places=1, null=True, blank=True,
    )
    cvss_environmental = models.DecimalField(
        max_digits=3, decimal_places=1, null=True, blank=True,
    )

    epss_score = models.DecimalField(
        max_digits=5, decimal_places=4, null=True, blank=True,
    )
    epss_percentile = models.DecimalField(
        max_digits=5, decimal_places=4, null=True, blank=True,
    )
    epss_fetched_at = models.DateTimeField(null=True, blank=True)
    nvd_fetched_at = models.DateTimeField(null=True, blank=True)

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        CONFIRMED = "confirmed", "Confirmed"
        REMEDIATED = "remediated", "Remediated"
        RISK_ACCEPTED = "risk_accepted", "Risk Accepted"
        FALSE_POSITIVE = "false_positive", "False Positive"

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.OPEN,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("report", "serial_no", "id")
        indexes = [models.Index(fields=["report", "serial_no"])]
        # No DB-level unique constraint on (report, serial_no): reorder swaps
        # rows one-by-one within a transaction, which would trip a non-deferred
        # constraint, and conditional constraints can't be deferred in Django.
        # Application code (_renumber_findings + atomic reorder) keeps it consistent.

    def __str__(self) -> str:
        return f"#{self.serial_no} {self.name}"

    @property
    def severity(self) -> str:
        if self.severity_override:
            return self.severity_override
        return derive_severity(self.cvss_base)


class FindingScreenshot(models.Model):
    finding = models.ForeignKey(
        Finding, on_delete=models.CASCADE, related_name="screenshots"
    )
    image = models.ImageField(upload_to=screenshot_path)
    caption = models.CharField(max_length=300, blank=True)
    order = models.PositiveIntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("finding", "order", "id")
        indexes = [models.Index(fields=["finding", "order"])]

    def __str__(self) -> str:
        return f"screenshot #{self.order} on finding {self.finding_id}"
