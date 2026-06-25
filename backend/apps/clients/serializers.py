"""Serializers for Client + Project."""
from __future__ import annotations

from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import Client, Project

User = get_user_model()


class ClientSerializer(serializers.ModelSerializer):
    project_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Client
        fields = (
            "id", "name", "code", "contact_email", "logo",
            "project_count", "created_at", "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at", "project_count")


class ProjectMemberSerializer(serializers.ModelSerializer):
    """Compact user shape used inside Project responses."""

    class Meta:
        model = User
        fields = ("id", "email", "first_name", "last_name", "role")


class ProjectSerializer(serializers.ModelSerializer):
    lead = ProjectMemberSerializer(read_only=True)
    members = ProjectMemberSerializer(many=True, read_only=True)
    client_name = serializers.CharField(source="client.name", read_only=True)

    lead_id = serializers.PrimaryKeyRelatedField(
        source="lead", queryset=User.objects.filter(is_active=True), write_only=True
    )
    member_ids = serializers.PrimaryKeyRelatedField(
        source="members", many=True,
        queryset=User.objects.filter(is_active=True),
        write_only=True, required=False,
    )

    class Meta:
        model = Project
        fields = (
            "id", "client", "client_name", "name", "scope",
            "start_date", "end_date",
            "lead", "members", "lead_id", "member_ids",
            "created_at", "updated_at",
        )
        read_only_fields = ("id", "client_name", "created_at", "updated_at")

    def create(self, validated_data: dict) -> Project:
        members = validated_data.pop("members", [])
        project = Project.objects.create(**validated_data)
        if members:
            project.members.set(members)
        return project

    def update(self, instance: Project, validated_data: dict) -> Project:
        members = validated_data.pop("members", None)
        for k, v in validated_data.items():
            setattr(instance, k, v)
        instance.save()
        if members is not None:
            instance.members.set(members)
        return instance
