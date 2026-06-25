"""Append-only audit trail for sensitive mutations."""
from __future__ import annotations

from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    """One row per registered model save / delete.

    `before` and `after` hold dicts of field values (only for tracked fields).
    On create, `before` is empty; on delete, `after` is empty.
    """

    class Action(models.TextChoices):
        CREATE = "create", "Create"
        UPDATE = "update", "Update"
        DELETE = "delete", "Delete"

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_events",
    )
    action = models.CharField(max_length=8, choices=Action.choices)

    # Target object — stored as "app_label.ModelName" + pk so we don't need
    # GenericForeignKey (cheaper to index, easier to query).
    object_type = models.CharField(max_length=64)
    object_id = models.CharField(max_length=64)
    object_repr = models.CharField(max_length=200, blank=True)

    before = models.JSONField(default=dict, blank=True)
    after = models.JSONField(default=dict, blank=True)

    ts = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-ts",)
        indexes = [
            models.Index(fields=["object_type", "object_id"]),
            models.Index(fields=["actor", "-ts"]),
        ]

    def __str__(self) -> str:
        return f"{self.ts:%Y-%m-%d %H:%M} {self.action} {self.object_type}#{self.object_id}"
