"""Phase 4 CVSS validation tests.

These exercise FindingSerializer.validate() to prove:
  1. A valid vector auto-fills base/temporal/environmental scores.
  2. A forged cvss_base is rejected.
  3. A malformed cvss_vector is rejected.

They instantiate the serializer in isolation (no DB writes) so they work
even when the test DB cannot be created.
"""
from decimal import Decimal

import pytest
from rest_framework.exceptions import ValidationError

from apps.findings.serializers import FindingSerializer


# Reference vectors from FIRST.org spec, cross-checked against the `cvss` lib.
VEC_98 = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"
VEC_81 = "CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H"


def _make_payload(**overrides) -> dict:
    """Minimal valid Finding payload; override any key as needed."""
    base = {
        "name": "Test Finding",
        "severity_override": "",
        "vuln_path_port_url": "",
        "vuln_parameter": "",
        "description": "",
        "recommendations": "",
        "references_text": "",
        "additional_observations": "",
        "cve_id": "",
        "cwe_ids": [],
        "cvss_vector": "",
        "cvss_base": None,
        "cvss_temporal": None,
        "cvss_environmental": None,
    }
    base.update(overrides)
    return base


class TestCvssValidationAutoFill:
    """A valid vector with no client-supplied scores should auto-fill them."""

    def test_auto_fills_98(self):
        data = _make_payload(cvss_vector=VEC_98)
        ser = FindingSerializer(data=data)
        ser.is_valid(raise_exception=True)
        assert ser.validated_data["cvss_base"] == Decimal("9.8")
        assert ser.validated_data["cvss_temporal"] == Decimal("9.8")
        assert ser.validated_data["cvss_environmental"] == Decimal("9.8")

    def test_auto_fills_81(self):
        data = _make_payload(cvss_vector=VEC_81)
        ser = FindingSerializer(data=data)
        ser.is_valid(raise_exception=True)
        assert ser.validated_data["cvss_base"] == Decimal("8.1")

    def test_canonical_vector_stored(self):
        data = _make_payload(cvss_vector=VEC_98)
        ser = FindingSerializer(data=data)
        ser.is_valid(raise_exception=True)
        assert ser.validated_data["cvss_vector"] == VEC_98


class TestCvssValidationForgedScore:
    """Submitting a score that doesn't match the vector must be rejected."""

    def test_forged_base_rejected(self):
        data = _make_payload(
            cvss_vector=VEC_98,
            cvss_base=Decimal("3.0"),  # real is 9.8
        )
        ser = FindingSerializer(data=data)
        with pytest.raises(ValidationError) as exc_info:
            ser.is_valid(raise_exception=True)
        assert "cvss_base" in exc_info.value.detail

    def test_forged_temporal_rejected(self):
        data = _make_payload(
            cvss_vector=VEC_98,
            cvss_temporal=Decimal("1.0"),
        )
        ser = FindingSerializer(data=data)
        with pytest.raises(ValidationError) as exc_info:
            ser.is_valid(raise_exception=True)
        assert "cvss_temporal" in exc_info.value.detail

    def test_forged_environmental_rejected(self):
        data = _make_payload(
            cvss_vector=VEC_98,
            cvss_environmental=Decimal("2.0"),
        )
        ser = FindingSerializer(data=data)
        with pytest.raises(ValidationError) as exc_info:
            ser.is_valid(raise_exception=True)
        assert "cvss_environmental" in exc_info.value.detail

    def test_correct_scores_accepted(self):
        """Submitting the correct matching score should pass validation."""
        data = _make_payload(
            cvss_vector=VEC_98,
            cvss_base=Decimal("9.8"),
            cvss_temporal=Decimal("9.8"),
            cvss_environmental=Decimal("9.8"),
        )
        ser = FindingSerializer(data=data)
        ser.is_valid(raise_exception=True)
        assert ser.validated_data["cvss_base"] == Decimal("9.8")


class TestCvssValidationMalformedVector:
    """Malformed CVSS vectors must be rejected."""

    def test_garbage_vector(self):
        data = _make_payload(cvss_vector="CVSS:3.1/GARBAGE")
        ser = FindingSerializer(data=data)
        with pytest.raises(ValidationError) as exc_info:
            ser.is_valid(raise_exception=True)
        assert "cvss_vector" in exc_info.value.detail

    def test_wrong_prefix(self):
        data = _make_payload(cvss_vector="CVSS:2.0/AV:N/AC:L/Au:N/C:C/I:C/A:C")
        ser = FindingSerializer(data=data)
        with pytest.raises(ValidationError) as exc_info:
            ser.is_valid(raise_exception=True)
        assert "cvss_vector" in exc_info.value.detail

    def test_empty_vector_is_allowed(self):
        """No vector at all → no scores, no error (Phase 3 compat)."""
        data = _make_payload(cvss_vector="")
        ser = FindingSerializer(data=data)
        ser.is_valid(raise_exception=True)
        assert ser.validated_data.get("cvss_base") is None
