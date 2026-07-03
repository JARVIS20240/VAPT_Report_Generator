"""ReportTemplate model for storing .docx templates."""
from __future__ import annotations

from django.conf import settings
from django.db import models


class ReportTemplate(models.Model):
    name = models.CharField(max_length=200)
    file = models.FileField(upload_to="templates/", blank=True, default="")
    is_default = models.BooleanField(default=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    detected_tags = models.JSONField(default=list, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name",)
        constraints = [
            models.UniqueConstraint(
                fields=["is_default"],
                condition=models.Q(is_default=True),
                name="unique_default_template",
            )
        ]

    def __str__(self) -> str:
        return self.name
