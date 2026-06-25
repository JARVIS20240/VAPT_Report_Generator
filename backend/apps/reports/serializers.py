"""Serializers for Report."""
from __future__ import annotations

from rest_framework import serializers

from apps.clients.models import Project

from .models import Report, ReportStatus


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
