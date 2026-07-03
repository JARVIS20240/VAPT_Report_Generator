"""Phase 4 CVSS validation tests.

These exercise FindingSerializer.validate() to prove:
  1. A valid vector auto-fills base/temporal/environmental scores.
  2. A forged cvss_base is rejected.
  3. A malformed cvss_vector is rejected.

They instantiate the serializer in isolation (no DB writes) so they work
even when the test DB cannot be created.
"""
from decimal import Decimal
from unittest.mock import patch, MagicMock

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


class TestEpssValidationAndPersistence:
    """Tests for EPSS clearing, ignoring client writes, and enrichment behavior."""

    def _create_dependencies(self):
        from django.contrib.auth import get_user_model
        from django.utils import timezone
        from apps.clients.models import Client, Project
        from apps.reports.models import Report

        User = get_user_model()
        user_obj = User.objects.create_user(
            username="testlead_" + str(timezone.now().timestamp()).replace(".", "_"),
            email="testlead@example.com",
            password="password",
            role="consultant",
        )
        client_obj = Client.objects.create(name="Test", code="TST", contact_email="test@example.com")
        project_obj = Project.objects.create(client=client_obj, name="Test Project", lead=user_obj)
        report_obj = Report.objects.create(project=project_obj, title="Test Report", submitter=user_obj)
        return report_obj

    @pytest.mark.django_db
    def test_client_null_clears_epss(self):
        from apps.findings.models import Finding
        from apps.findings.serializers import FindingSerializer

        report_obj = self._create_dependencies()
        finding = Finding.objects.create(
            report=report_obj,
            name="Test Finding",
            epss_score=Decimal("1.0000"),
            epss_percentile=Decimal("1.0000"),
        )

        data = {
            "epss_score": None,
            "epss_percentile": None,
        }
        ser = FindingSerializer(instance=finding, data=data, partial=True)
        ser.is_valid(raise_exception=True)
        saved_finding = ser.save()

        assert saved_finding.epss_score is None
        assert saved_finding.epss_percentile is None

    @pytest.mark.django_db
    def test_client_non_null_ignored(self):
        from apps.findings.models import Finding
        from apps.findings.serializers import FindingSerializer

        report_obj = self._create_dependencies()
        finding = Finding.objects.create(
            report=report_obj,
            name="Test Finding",
            epss_score=Decimal("0.1234"),
            epss_percentile=Decimal("0.5678"),
        )

        data = {
            "epss_score": Decimal("0.9999"),
            "epss_percentile": Decimal("0.9999"),
        }
        ser = FindingSerializer(instance=finding, data=data, partial=True)
        ser.is_valid(raise_exception=True)
        saved_finding = ser.save()

        assert saved_finding.epss_score == Decimal("0.1234")
        assert saved_finding.epss_percentile == Decimal("0.5678")

    @pytest.mark.django_db
    def test_client_non_null_ignored_on_create(self):
        from apps.findings.serializers import FindingSerializer

        data = _make_payload(
            epss_score=Decimal("0.9999"),
            epss_percentile=Decimal("0.9999"),
        )
        ser = FindingSerializer(data=data)
        ser.is_valid(raise_exception=True)
        assert ser.validated_data.get("epss_score") is None
        assert ser.validated_data.get("epss_percentile") is None

    @pytest.mark.django_db
    @patch("apps.findings.views.get_epss_enrichment")
    @patch("apps.findings.views.get_cve_enrichment")
    def test_enrichment_clears_epss_when_unavailable(self, mock_cve, mock_epss):
        from apps.findings.models import Finding
        from apps.findings.views import enrich_finding_from_cve
        from unittest.mock import patch

        report_obj = self._create_dependencies()
        finding = Finding.objects.create(
            report=report_obj,
            name="Test Finding",
            cve_id="CVE-2026-55952",
            epss_score=Decimal("1.0000"),
            epss_percentile=Decimal("1.0000"),
        )

        mock_cve.return_value = {
            "cve_id": "CVE-2026-55952",
            "description": "CVE-2026-55952 desc",
            "cvss_vector": "",
            "cvss_base": None,
            "cwes": ["CWE-1284"],
        }
        mock_epss.side_effect = Exception("EPSS not found")

        enrich_finding_from_cve(finding)

        finding.refresh_from_db()
        assert finding.epss_score is None
        assert finding.epss_percentile is None
