"""Serializers for Finding + FindingScreenshot."""
from __future__ import annotations

from decimal import Decimal

from rest_framework import serializers

from apps.cvss.services import CvssVectorError
from apps.cvss.services import score as cvss_score

from .models import Finding, FindingScreenshot, derive_severity


class FindingScreenshotSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = FindingScreenshot
        fields = (
            "id", "finding", "image", "image_url",
            "caption", "order",
            "created_at", "updated_at",
        )
        read_only_fields = (
            "id", "finding", "image", "image_url",
            "order", "created_at", "updated_at",
        )

    def get_image_url(self, obj: FindingScreenshot) -> str | None:
        if not obj.image:
            return None
        request = self.context.get("request")
        url = obj.image.url
        return request.build_absolute_uri(url) if request else url


class FindingSerializer(serializers.ModelSerializer):
    severity = serializers.CharField(read_only=True)
    severity_derived = serializers.SerializerMethodField()
    screenshots = FindingScreenshotSerializer(many=True, read_only=True)

    class Meta:
        model = Finding
        fields = (
            "id", "report", "serial_no", "name",
            "severity", "severity_override", "severity_derived",
            "vuln_path_port_url", "vuln_parameter",
            "description", "recommendations", "references_text",
            "additional_observations",
            "cve_id", "cwe_ids",
            "cvss_vector", "cvss_base", "cvss_temporal", "cvss_environmental",
            "epss_score", "epss_percentile", "epss_fetched_at", "nvd_fetched_at",
            "screenshots",
            "created_at", "updated_at",
        )
        read_only_fields = (
            "id", "report", "serial_no", "severity", "severity_derived",
            "epss_score", "epss_percentile", "epss_fetched_at", "nvd_fetched_at",
            "created_at", "updated_at",
        )

    def get_severity_derived(self, obj: Finding) -> str:
        return derive_severity(obj.cvss_base)

    def validate_cvss_base(self, value):
        if value is not None and (value < Decimal("0.0") or value > Decimal("10.0")):
            raise serializers.ValidationError("CVSS base score must be between 0.0 and 10.0.")
        return value

    def validate_cvss_temporal(self, value):
        if value is not None and (value < Decimal("0.0") or value > Decimal("10.0")):
            raise serializers.ValidationError("CVSS temporal score must be between 0.0 and 10.0.")
        return value

    def validate_cvss_environmental(self, value):
        if value is not None and (value < Decimal("0.0") or value > Decimal("10.0")):
            raise serializers.ValidationError("CVSS environmental score must be between 0.0 and 10.0.")
        return value

    def validate(self, attrs: dict) -> dict:
        """For Phase-4, we enforce strict server-side CVSS validation.

        Behavior:
        - If a CVSS vector is provided or exists on the instance, we validate it.
        - If invalid, we raise a ValidationError (which results in a 400 Bad Request).
        - If valid, we unconditionally overwrite cvss_base, cvss_temporal, and cvss_environmental
          with the server-computed values to prevent forged score entry.
        """
        vector = attrs.get(
            "cvss_vector",
            self.instance.cvss_vector if self.instance else "",
        )
        if vector and vector.strip():
            try:
                result = cvss_score(vector)
                attrs["cvss_vector"] = result.get("vector", vector)
                attrs["cvss_base"] = Decimal(str(result["base"]))
                attrs["cvss_temporal"] = Decimal(str(result["temporal"]))
                attrs["cvss_environmental"] = Decimal(str(result["environmental"]))
            except CvssVectorError as exc:
                raise serializers.ValidationError({"cvss_vector": str(exc)})
            except Exception as exc:
                raise serializers.ValidationError({"cvss_vector": f"Invalid CVSS vector: {exc}"})

        return attrs
