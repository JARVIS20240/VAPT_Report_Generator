"""
Serializers for AuditLog (Phase 8, Piece 8.4).
"""
from __future__ import annotations

from rest_framework import serializers

from apps.audit.models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    actor_id = serializers.IntegerField(source="actor.id", read_only=True, allow_null=True)
    actor_name = serializers.SerializerMethodField()
    ts = serializers.DateTimeField(format="iso-8601")

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "actor_id",
            "actor_name",
            "action",
            "object_type",
            "object_id",
            "object_repr",
            "before",
            "after",
            "ts",
        ]

    def get_actor_name(self, obj: AuditLog) -> str:
        if not obj.actor:
            return ""
        return obj.actor.get_full_name().strip() or obj.actor.email
