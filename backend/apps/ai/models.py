"""AICall audit model — records AI prompts, provider responses, and user decisions."""
from __future__ import annotations

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class AICall(models.Model):
    class Feature(models.TextChoices):
        RECOMMENDATIONS = "recommendations", "Recommendations"
        POLISH_DESCRIPTION = "polish_description", "Polish Description"
        EXECUTIVE_SUMMARY = "executive_summary", "Executive Summary"
        SUGGEST_TITLE = "suggest_title", "Suggest Title"
        GENERATE_FINDING = "generate_finding", "Generate Finding"
        CAPTION = "caption", "Caption"

    class Provider(models.TextChoices):
        HUGGINGFACE = "huggingface", "Hugging Face"
        GROQ = "groq", "Groq"
        CLAUDE = "claude", "Anthropic Claude"
        GEMINI = "gemini", "Google Gemini"

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ai_calls",
    )
    feature = models.CharField(max_length=30, choices=Feature.choices)
    provider = models.CharField(max_length=20, choices=Provider.choices)
    model = models.CharField(max_length=200)
    prompt_version = models.CharField(max_length=20)

    finding = models.ForeignKey(
        "findings.Finding",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ai_calls",
    )
    report = models.ForeignKey(
        "reports.Report",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ai_calls",
    )

    input_hash = models.CharField(max_length=64)
    input_redacted = models.TextField()
    output = models.TextField(blank=True, default="")
    accepted = models.BooleanField(null=True, blank=True, default=None)

    succeeded = models.BooleanField(default=True)
    error_message = models.TextField(blank=True, default="")

    tokens_in = models.IntegerField(null=True, blank=True)
    tokens_out = models.IntegerField(null=True, blank=True)
    latency_ms = models.IntegerField(null=True, blank=True)
    ts = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-ts"]
        indexes = [
            models.Index(fields=["actor", "ts"]),
            models.Index(fields=["feature", "ts"]),
        ]

    def clean(self) -> None:
        super().clean()
        has_finding = self.finding_id is not None or self.finding is not None
        has_report = self.report_id is not None or self.report is not None

        if has_finding and has_report:
            raise ValidationError("AICall cannot be linked to both a finding and a report.")
        if not has_finding and not has_report and self.feature != self.Feature.CAPTION:
            raise ValidationError("AICall must be linked to either a finding or a report.")

        if (
            self.feature in (
                self.Feature.RECOMMENDATIONS,
                self.Feature.POLISH_DESCRIPTION,
                self.Feature.SUGGEST_TITLE,
            )
            and not has_finding
        ):
            raise ValidationError(f"Feature '{self.feature}' requires a finding.")
        if (
            self.feature in (
                self.Feature.EXECUTIVE_SUMMARY,
                self.Feature.GENERATE_FINDING,
            )
            and not has_report
        ):
            raise ValidationError(f"Feature '{self.feature}' requires a report.")

    def save(self, *args, **kwargs) -> None:
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        target = f"Finding#{self.finding_id}" if self.finding_id else f"Report#{self.report_id}"
        return f"{self.ts:%Y-%m-%d %H:%M} {self.feature} ({self.provider}) -> {target}"
