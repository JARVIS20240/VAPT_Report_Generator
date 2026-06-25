"""Tiny serializers for the /api/cvss/* helper endpoints."""
from __future__ import annotations

from rest_framework import serializers


class ScoreInputSerializer(serializers.Serializer):
    vector = serializers.CharField(max_length=200)


class ScoreOutputSerializer(serializers.Serializer):
    vector = serializers.CharField()
    base = serializers.DecimalField(max_digits=3, decimal_places=1)
    temporal = serializers.DecimalField(max_digits=3, decimal_places=1)
    environmental = serializers.DecimalField(max_digits=3, decimal_places=1)
    severity = serializers.CharField()
    severity_base = serializers.CharField()
    severity_temporal = serializers.CharField()
    severity_environmental = serializers.CharField()


class ParseOutputSerializer(serializers.Serializer):
    vector = serializers.CharField()
    metrics = serializers.DictField(child=serializers.CharField())
