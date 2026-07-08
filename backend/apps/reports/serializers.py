"""Serializers for Report."""
from __future__ import annotations

from rest_framework import serializers

from apps.clients.models import Project

from .models import Report, ReportStatus, SharedReportContext


class ReportSerializer(serializers.ModelSerializer):
    project_id = serializers.PrimaryKeyRelatedField(
        source="project", queryset=Project.objects.all(), write_only=True,
    )
    project_name = serializers.CharField(source="project.name", read_only=True)
    client_id = serializers.IntegerField(source="project.client_id", read_only=True)
    client_name = serializers.CharField(source="project.client.name", read_only=True)
    submitter_email = serializers.CharField(source="submitter.email", read_only=True)
    is_locked = serializers.BooleanField(read_only=True)

    class Meta:
        model = Report
        fields = (
            "id",
            "project", "project_id", "project_name", "client_id", "client_name",
            "title", "report_code", "type", "status", "is_locked",
            "submitter", "submitter_email",
            "submitted_on", "test_start", "test_end",
            "testbed_description", "contact_person",
            "template",
            "created_at", "updated_at",
        )
        read_only_fields = (
            "id", "project", "project_name", "client_id", "client_name",
            "submitter", "submitter_email", "is_locked",
            "created_at", "updated_at",
        )

    def validate_status(self, value: str) -> str:
        if value not in ReportStatus.values:
            raise serializers.ValidationError(
                f"Invalid status; must be one of {ReportStatus.values}."
            )
        return value


class SharedReportContextSerializer(serializers.ModelSerializer):
    """
    Validates report context arrays.
    PATCH requests replace the entire array (frontend must send the complete array).
    Outputs a flat dictionary shape as required by Phase 7 rendering.
    """
    class Meta:
        model = SharedReportContext
        fields = (
            "vulnerable_location",
            "key_observations",
            "draft_key_observations",
            "manpower",
            "standards",
            "tools",
        )

    def validate_manpower(self, value):
        if not isinstance(value, list):
            raise serializers.ValidationError("Must be a list.")
        for item in value:
            if not isinstance(item, dict) or "name" not in item or "role" not in item:
                raise serializers.ValidationError("Each item must have 'name' and 'role'.")
            if set(item.keys()) != {"name", "role"}:
                raise serializers.ValidationError("Extra keys are not allowed in manpower row.")
        return value

    def validate_standards(self, value):
        if not isinstance(value, list):
            raise serializers.ValidationError("Must be a list.")
        for item in value:
            if not isinstance(item, dict) or "standard" not in item or "version" not in item or "applicability" not in item:
                raise serializers.ValidationError("Each item must have 'standard', 'version', and 'applicability'.")
            if set(item.keys()) != {"standard", "version", "applicability"}:
                raise serializers.ValidationError("Extra keys are not allowed in standards row.")
        return value

    def validate_tools(self, value):
        if not isinstance(value, list):
            raise serializers.ValidationError("Must be a list.")
        for item in value:
            if not isinstance(item, dict) or "tool" not in item or "version" not in item or "purpose" not in item:
                raise serializers.ValidationError("Each item must have 'tool', 'version', and 'purpose'.")
            if set(item.keys()) != {"tool", "version", "purpose"}:
                raise serializers.ValidationError("Extra keys are not allowed in tools row.")
        return value
