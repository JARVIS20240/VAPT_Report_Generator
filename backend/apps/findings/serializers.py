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
            "epss_fetched_at", "nvd_fetched_at",
            "created_at", "updated_at",
        )

    def to_internal_value(self, data):
        # Convert empty strings to None for nullable numeric fields
        data = dict(data)
        for field in ("cvss_base", "cvss_temporal", "cvss_environmental", "epss_score", "epss_percentile"):
            if field in data and data[field] == "":
                data[field] = None
        return super().to_internal_value(data)

    def get_severity_derived(self, obj: Finding) -> str:
        return derive_severity(obj.cvss_base)

    def validate_epss_score(self, value):
        # Allow null to clear the field.
        # Ignore non-null client values by preserving the existing DB value (or None if creating).
        if value is None:
            return value
        if self.instance:
            return self.instance.epss_score
        return None

    def validate_epss_percentile(self, value):
        # Allow null to clear the field.
        # Ignore non-null client values by preserving the existing DB value (or None if creating).
        if value is None:
            return value
        if self.instance:
            return self.instance.epss_percentile
        return None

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
        """Phase 4 strict CVSS validation.

        Behavior:
        - If cvss_vector is provided and malformed, reject with ValidationError.
        - Recompute base/temporal/environmental from the vector server-side.
        - If the client also provides score fields, they must match the
          computed values (tolerance: 0.0).  Reject mismatches.
        - If score fields are absent, auto-fill them from the vector.
        - No vector → scores may be set to None (Phase 3 compat: manual clear).
        """
        vector = attrs.get(
            "cvss_vector",
            self.instance.cvss_vector if self.instance else "",
        )
        if vector:
            try:
                result = cvss_score(vector)
            except CvssVectorError as exc:
                raise serializers.ValidationError(
                    {"cvss_vector": str(exc)}
                )

            # Canonicalize the stored vector string.
            attrs["cvss_vector"] = result.get("vector", vector)

            # For each score field: reject forged values, auto-fill missing.
            for field, computed_key in (
                ("cvss_base", "base"),
                ("cvss_temporal", "temporal"),
                ("cvss_environmental", "environmental"),
            ):
                computed = Decimal(str(result[computed_key]))
                submitted = attrs.get(field)
                if submitted is not None:
                    if Decimal(str(submitted)) != computed:
                        raise serializers.ValidationError(
                            {field: f"Submitted {submitted} does not match "
                                    f"computed {computed} from vector."}
                        )
                else:
                    attrs[field] = computed

        return attrs

