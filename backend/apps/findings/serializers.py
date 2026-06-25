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

    def validate(self, attrs: dict) -> dict:
        """If cvss_vector is supplied, scores are recomputed and forgery rejected.

        Behavior:
        - vector present → recompute base/temporal/environmental. Any client-
          supplied scalar that disagrees (mismatch > 0.0 after 1dp rounding)
          is rejected with 400. Missing scalars are auto-filled from the
          computed values.
        - vector cleared on PATCH → blank the scores to keep state consistent.
        - vector absent on POST  → manual-entry path; whatever scalars the
          client sent pass through unchanged.
        - vector malformed → 400 with the lib's error message.
        """
        # On PATCH, attrs only contains fields the client touched. Fall back
        # to the existing instance value so callers can clear/keep scores by
        # only sending the vector.
        vector_in_payload = "cvss_vector" in attrs
        vector = attrs.get(
            "cvss_vector",
            self.instance.cvss_vector if self.instance else "",
        )
        if not vector:
            if vector_in_payload:
                attrs["cvss_base"] = None
                attrs["cvss_temporal"] = None
                attrs["cvss_environmental"] = None
            return attrs

        try:
            result = cvss_score(vector)
        except CvssVectorError as exc:
            raise serializers.ValidationError({"cvss_vector": [str(exc)]}) from exc

        attrs["cvss_vector"] = result["vector"]  # canonical form

        errors: dict[str, list[str]] = {}
        for field, computed_key in (
            ("cvss_base", "base"),
            ("cvss_temporal", "temporal"),
            ("cvss_environmental", "environmental"),
        ):
            computed = Decimal(result[computed_key])
            if field in attrs and attrs[field] is not None:
                supplied = Decimal(attrs[field])
                if supplied != computed:
                    errors[field] = [
                        f"does not match vector (got {supplied}, expected {computed})"
                    ]
            attrs[field] = computed

        if errors:
            raise serializers.ValidationError(errors)
        return attrs
