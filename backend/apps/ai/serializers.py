"""Serializers for AI app (Phase 9, Piece 9.8)."""
from __future__ import annotations

from rest_framework import serializers

from apps.ai.models import AICall


class AICallSerializer(serializers.ModelSerializer):
    """Serializer for AICall audit records in the admin viewer."""

    actor_email = serializers.EmailField(source="actor.email", read_only=True)
    actor_name = serializers.CharField(source="actor.get_full_name", read_only=True)
    finding_serial = serializers.IntegerField(source="finding.serial_no", read_only=True, allow_null=True)
    report_code = serializers.CharField(source="report.report_code", read_only=True, allow_null=True)

    class Meta:
        model = AICall
        fields = [
            "id",
            "actor",
            "actor_email",
            "actor_name",
            "feature",
            "provider",
            "model",
            "prompt_version",
            "finding",
            "finding_serial",
            "report",
            "report_code",
            "input_hash",
            "input_redacted",
            "output",
            "accepted",
            "succeeded",
            "error_message",
            "tokens_in",
            "tokens_out",
            "latency_ms",
            "ts",
        ]
        read_only_fields = fields
