"""Serializers for Finding + FindingScreenshot."""
from __future__ import annotations

from decimal import Decimal

from rest_framework import serializers

from apps.cvss.services import CvssVectorError
from apps.cvss.services import score as cvss_score

from .models import Finding, FindingScreenshot, derive_severity


class FindingScreenshotSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()
    file_path = serializers.SerializerMethodField()

    class Meta:
        model = FindingScreenshot
        fields = (
            "id", "finding", "image", "image_url", "file_path",
            "caption", "order",
            "created_at", "updated_at",
        )
        read_only_fields = (
            "id", "finding", "image", "image_url", "file_path",
            "order", "created_at", "updated_at",
        )

    def get_image_url(self, obj: FindingScreenshot) -> str | None:
        if not obj.image:
            return None
        request = self.context.get("request")
        url = obj.image.url
        return request.build_absolute_uri(url) if request else url

    def get_file_path(self, obj: FindingScreenshot) -> str | None:
        if not obj.image:
            return None
        return obj.image.path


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
        """For Phase-3, we allow manual entry of scores alongside optional vectors.

        Behavior:
        - Users manually enter scores, which are validated between 0.0 and 10.0.
        - Mismatched or invalid cvss_vector is non-blocking. Defer strict checks to Phase 4.
        - Auto-fill base/temporal/environmental scores from vector only if they are not provided
          in the payload and not already present on the instance.
        """
        vector = attrs.get(
            "cvss_vector",
            self.instance.cvss_vector if self.instance else "",
        )
        if vector:
            try:
                result = cvss_score(vector)
                attrs["cvss_vector"] = result.get("vector", vector)

                # Auto-fill missing values only if they are not in the payload and not on the instance
                for field, computed_key in (
                    ("cvss_base", "base"),
                    ("cvss_temporal", "temporal"),
                    ("cvss_environmental", "environmental"),
                ):
                    val_in_attrs = attrs.get(field)
                    val_on_instance = getattr(self.instance, field, None) if self.instance else None
                    if val_in_attrs is None and val_on_instance is None:
                        attrs[field] = Decimal(result[computed_key])
            except Exception:
                # Stale, mismatched, or malformed vectors do not block saving in Phase 3.
                pass

        return attrs
