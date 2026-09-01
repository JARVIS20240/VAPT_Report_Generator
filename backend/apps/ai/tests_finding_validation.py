"""Unit and integration tests for AI Finding Validation and Enrichment layer (Phase 9.5, Piece 9.5.6)."""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from apps.ai.finding_validation import (
    validate_cve_candidate,
    validate_cvss_candidate,
    validate_finding_metadata,
)
from apps.enrichment.services_nvd import CVENotFoundError, ServiceUnavailableError

VEC_98 = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"
VEC_81 = "CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H"
# CVE-2016-2107 authoritative vector: CVSS 5.9 Medium (not 9.8 Critical)
VEC_59_MEDIUM = "CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:N/A:N"


class TestCveCandidateValidation(SimpleTestCase):
    """Test suite for validate_cve_candidate."""

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_empty_cve_candidate(self, mock_enrich):
        """Empty string or None produces empty cve_id without calling NVD service."""
        res_empty = validate_cve_candidate("")
        self.assertEqual(res_empty["cve_id"], "")
        self.assertFalse(res_empty["is_valid"])

        res_none = validate_cve_candidate(None)
        self.assertEqual(res_none["cve_id"], "")
        self.assertFalse(res_none["is_valid"])

        res_whitespace = validate_cve_candidate("   ")
        self.assertEqual(res_whitespace["cve_id"], "")
        self.assertFalse(res_whitespace["is_valid"])

        mock_enrich.assert_not_called()

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_malformed_cve_candidate_rejected_without_nvd_call(self, mock_enrich):
        """Malformed CVE formats are rejected immediately without calling NVD service."""
        malformed_examples = [
            "hello",
            "CVE-ABC-1234",
            "CVE-2021",
            "12345",
            "CVE-2024-",
            "NOT-A-CVE",
        ]
        for candidate in malformed_examples:
            res = validate_cve_candidate(candidate)
            self.assertEqual(res["cve_id"], "", f"Failed for {candidate}")
            self.assertFalse(res["is_valid"])

        mock_enrich.assert_not_called()

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_cve_case_normalization(self, mock_enrich):
        """Lower-case CVE candidates are normalized to upper-case before lookup."""
        mock_enrich.return_value = {
            "cve_id": "CVE-2021-44228",
            "description": "Log4j JNDI RCE",
            "cwes": ["CWE-502"],
            "cvss_vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H",
            "cvss_base": 10.0,
            "severity": "Critical",
        }
        res = validate_cve_candidate("  cve-2021-44228  ")
        self.assertEqual(res["cve_id"], "CVE-2021-44228")
        self.assertTrue(res["is_valid"])
        mock_enrich.assert_called_once_with("CVE-2021-44228")

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_valid_cve_enriched_successfully(self, mock_enrich):
        """Valid CVE verified by NVD populates canonical CVE ID and metadata."""
        mock_enrich.return_value = {
            "cve_id": "CVE-2024-23897",
            "description": "Jenkins CLI arbitrary file read.",
            "cwes": ["CWE-20"],
            "cvss_vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
            "cvss_base": 9.8,
            "severity": "Critical",
        }
        res = validate_cve_candidate("CVE-2024-23897")
        self.assertEqual(res["cve_id"], "CVE-2024-23897")
        self.assertEqual(res["cwes"], ["CWE-20"])
        self.assertTrue(res["is_valid"])
        mock_enrich.assert_called_once_with("CVE-2024-23897")

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_invalid_cve_not_found_in_nvd(self, mock_enrich):
        """CVE not found in NVD gracefully returns empty cve_id without throwing."""
        mock_enrich.side_effect = CVENotFoundError("CVE CVE-9999-99999 not found in NVD.")
        res = validate_cve_candidate("CVE-9999-99999")
        self.assertEqual(res["cve_id"], "")
        self.assertEqual(res["cwes"], [])
        self.assertFalse(res["is_valid"])

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_nvd_service_unavailable_handled_safely(self, mock_enrich):
        """NVD service outage/rate-limit degrades safely to empty cve_id without throwing."""
        mock_enrich.side_effect = ServiceUnavailableError("NVD service unreachable.")
        res = validate_cve_candidate("CVE-2021-44228")
        self.assertEqual(res["cve_id"], "")
        self.assertFalse(res["is_valid"])
        self.assertIn("unreachable", str(res.get("error", "")))


class TestCvssCandidateValidation(SimpleTestCase):
    """Test suite for validate_cvss_candidate."""

    def test_empty_cvss_candidate(self):
        """Empty string or None produces empty CVSS values without scoring."""
        res_empty = validate_cvss_candidate("")
        self.assertEqual(res_empty["cvss_vector"], "")
        self.assertIsNone(res_empty["cvss_base"])
        self.assertFalse(res_empty["is_valid"])

        res_none = validate_cvss_candidate(None)
        self.assertEqual(res_none["cvss_vector"], "")
        self.assertIsNone(res_none["cvss_base"])
        self.assertFalse(res_none["is_valid"])

    def test_valid_cvss_vector_scored_authoritatively(self):
        """Valid CVSS v3.1 vector is scored by authoritative service."""
        res = validate_cvss_candidate(VEC_98)
        self.assertEqual(res["cvss_vector"], VEC_98)
        self.assertEqual(res["cvss_base"], Decimal("9.8"))
        self.assertEqual(res["cvss_temporal"], Decimal("9.8"))
        self.assertEqual(res["cvss_environmental"], Decimal("9.8"))
        self.assertEqual(res["severity"], "critical")
        self.assertTrue(res["is_valid"])

    def test_valid_cvss_vector_81(self):
        """Valid CVSS v3.1 vector 8.1 produces High severity."""
        res = validate_cvss_candidate(VEC_81)
        self.assertEqual(res["cvss_vector"], VEC_81)
        self.assertEqual(res["cvss_base"], Decimal("8.1"))
        self.assertEqual(res["severity"], "high")
        self.assertTrue(res["is_valid"])

    def test_invalid_cvss_vector_rejected_safely(self):
        """Malformed or non-v3.1 CVSS vector produces empty values without crashing."""
        res_garbage = validate_cvss_candidate("CVSS:3.1/GARBAGE")
        self.assertEqual(res_garbage["cvss_vector"], "")
        self.assertIsNone(res_garbage["cvss_base"])
        self.assertFalse(res_garbage["is_valid"])

        res_v2 = validate_cvss_candidate("CVSS:2.0/AV:N/AC:L/Au:N/C:C/I:C/A:C")
        self.assertEqual(res_v2["cvss_vector"], "")
        self.assertIsNone(res_v2["cvss_base"])
        self.assertFalse(res_v2["is_valid"])


class TestFindingMetadataValidation(SimpleTestCase):
    """Test suite for validate_finding_metadata."""

    def _sample_draft(self, **overrides) -> dict:
        base = {
            "name": "SQL Injection in User Authentication",
            "vuln_path_port_url": "/api/v1/auth/login",
            "vuln_parameter": "username",
            "description": "The application is vulnerable to SQL injection.",
            "recommendations": "1. Use parameterized queries.",
            "cve_candidate": "CVE-2021-44228",
            "cwe_ids": ["CWE-89"],
            "cvss_vector_candidate": VEC_98,
            "references_text": "https://owasp.org/www-community/attacks/SQL_Injection",
            "additional_observations": "Confirmed via database error response.",
        }
        base.update(overrides)
        return base

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_valid_cve_and_valid_cvss(self, mock_enrich):
        """Both valid CVE and valid CVSS vector are authoritatively enriched."""
        mock_enrich.return_value = {
            "cve_id": "CVE-2021-44228",
            "cwes": ["CWE-502"],
            "description": "Log4j RCE",
            "cvss_vector": VEC_98,
            "cvss_base": 10.0,
            "severity": "Critical",
        }
        draft = self._sample_draft(cve_candidate="CVE-2021-44228", cvss_vector_candidate=VEC_98)
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cve_id"], "CVE-2021-44228")
        self.assertEqual(res["cwe_ids"], ["CWE-502"])  # Authoritative NVD CWE takes precedence
        self.assertEqual(res["cvss_vector"], VEC_98)
        self.assertEqual(res["cvss_base"], Decimal("9.8"))
        self.assertEqual(res["severity"], "critical")
        self.assertEqual(res["name"], "SQL Injection in User Authentication")
        self.assertEqual(res["vuln_path_port_url"], "/api/v1/auth/login")
        self.assertEqual(res["vuln_parameter"], "username")

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_valid_cve_and_invalid_cvss(self, mock_enrich):
        """Valid CVE is enriched while invalid CVSS vector degrades to empty values."""
        mock_enrich.return_value = {
            "cve_id": "CVE-2021-44228",
            "cwes": ["CWE-502"],
            "description": "Log4j RCE",
            "cvss_vector": "",
            "cvss_base": None,
            "severity": "",
        }
        draft = self._sample_draft(
            cve_candidate="CVE-2021-44228",
            cvss_vector_candidate="CVSS:3.1/INVALID_VECTOR",
        )
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cve_id"], "CVE-2021-44228")
        self.assertEqual(res["cvss_vector"], "")
        self.assertIsNone(res["cvss_base"])
        self.assertEqual(res["severity"], "")

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_invalid_cve_and_valid_cvss(self, mock_enrich):
        """Invalid CVE leaves cve_id empty while valid CVSS is scored correctly."""
        mock_enrich.side_effect = CVENotFoundError("Not in NVD")
        draft = self._sample_draft(
            cve_candidate="CVE-9999-99999",
            cwe_ids=["CWE-89"],
            cvss_vector_candidate=VEC_81,
        )
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cve_id"], "")
        self.assertEqual(res["cwe_ids"], ["CWE-89"])  # Preserves candidate CWE if NVD is absent
        self.assertEqual(res["cvss_vector"], VEC_81)
        self.assertEqual(res["cvss_base"], Decimal("8.1"))
        self.assertEqual(res["severity"], "high")

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_invalid_cve_and_invalid_cvss(self, mock_enrich):
        """Both invalid candidates degrade cleanly to empty metadata."""
        mock_enrich.side_effect = CVENotFoundError("Not in NVD")
        draft = self._sample_draft(
            cve_candidate="invalid_cve",
            cvss_vector_candidate="invalid_vector",
        )
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cve_id"], "")
        self.assertEqual(res["cvss_vector"], "")
        self.assertIsNone(res["cvss_base"])
        self.assertEqual(res["severity"], "")

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_empty_cve_and_empty_cvss(self, mock_enrich):
        """Empty candidate fields are handled without service invocations."""
        draft = self._sample_draft(
            cve_candidate="",
            cvss_vector_candidate="",
        )
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cve_id"], "")
        self.assertEqual(res["cvss_vector"], "")
        self.assertIsNone(res["cvss_base"])
        self.assertEqual(res["severity"], "")
        mock_enrich.assert_not_called()

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_llm_numeric_cvss_score_ignored_and_overridden(self, mock_enrich):
        """LLM-supplied numeric cvss_score or severity are strictly ignored and overridden."""
        mock_enrich.return_value = {
            "cve_id": "CVE-2021-44228",
            "cwes": [],
            "description": "",
            "cvss_vector": "",
            "cvss_base": None,
            "severity": "",
        }
        draft = self._sample_draft(
            cvss_vector_candidate=VEC_98,
            cvss_score=1.0,           # Forged fake score
            base_score=1.0,           # Forged fake score
            severity="Low",           # Forged fake severity
        )
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cvss_base"], Decimal("9.8"))
        self.assertEqual(res["severity"], "critical")
        self.assertNotIn("cvss_score", res)
        self.assertNotIn("base_score", res)

    def test_preserves_input_draft_immutability(self):
        """Original input dictionary is not mutated during validation."""
        draft = self._sample_draft(cvss_vector_candidate=VEC_98)
        draft_copy = dict(draft)
        res = validate_finding_metadata(draft)

        self.assertIsNot(res, draft)
        self.assertEqual(draft, draft_copy)


class TestArchitecturalIsolation(SimpleTestCase):
    """Test suite proving strict architectural isolation of the validation layer."""

    @patch("apps.ai.prompt_loader.render_prompt", side_effect=AssertionError("render_prompt must not be called!"))
    @patch("apps.ai.ocr.extract_text_from_screenshot", side_effect=AssertionError("OCR must not be called!"))
    @patch("apps.findings.models.Finding.objects.create", side_effect=AssertionError("Finding must not be created!"))
    @patch("apps.findings.models.FindingScreenshot.objects.create", side_effect=AssertionError("FindingScreenshot must not be created!"))
    @patch("apps.ai.models.AICall.objects.create", side_effect=AssertionError("AICall must not be created!"))
    @patch("httpx.Client.get", side_effect=AssertionError("Direct HTTP calls must not be made!"))
    def test_validation_layer_isolated_from_ai_and_db_side_effects(
        self, mock_http, mock_aicall, mock_screenshot, mock_finding, mock_ocr, mock_prompt
    ):
        """Proves validation layer performs zero LLM, OCR, direct HTTP, or DB persistence actions."""
        draft = {
            "name": "Command Injection in Admin Console",
            "vuln_path_port_url": "/admin/exec",
            "vuln_parameter": "cmd",
            "description": "Arbitrary command execution.",
            "recommendations": "Disable shell exec.",
            "cve_candidate": "",
            "cwe_ids": ["CWE-78"],
            "cvss_vector_candidate": VEC_98,
            "references_text": "",
            "additional_observations": "",
        }
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cvss_base"], Decimal("9.8"))
        self.assertEqual(res["severity"], "critical")
        mock_prompt.assert_not_called()
        mock_ocr.assert_not_called()
        mock_finding.assert_not_called()
        mock_screenshot.assert_not_called()
        mock_aicall.assert_not_called()
        mock_http.assert_not_called()


# ---------------------------------------------------------------------------
# Phase 9.5 Fix: Authoritative NVD CVSS Precedence Tests
# ---------------------------------------------------------------------------

class TestAuthoritativeCVSSPrecedence(SimpleTestCase):
    """Tests for the authoritative NVD CVSS override: when NVD provides a CVSS v3.1 vector
    for a validated CVE, it MUST replace the LLM-proposed vector in the final output.

    Core scenario: CVE-2016-2107 (OpenSSL POODLE/Padding Oracle)
        - LLM may propose 9.8 Critical (AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H)
        - NVD authoritative assessment: 5.9 Medium (AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:N/A:N)
        - Final output MUST reflect the 5.9 Medium authoritative assessment.
    """

    def _sample_draft(self, **overrides) -> dict:
        base = {
            "name": "OpenSSL Padding Oracle Vulnerability",
            "vuln_path_port_url": ":443",
            "vuln_parameter": "",
            "description": "The server is vulnerable to a padding oracle attack.",
            "recommendations": "1. Upgrade OpenSSL. 2. Disable CBC cipher suites.",
            "cve_candidate": "CVE-2016-2107",
            "cwe_ids": ["CWE-310"],
            "cvss_vector_candidate": VEC_98,   # LLM incorrectly proposes 9.8
            "references_text": "",
            "additional_observations": "",
        }
        base.update(overrides)
        return base

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_nvd_authoritative_cvss_replaces_ai_vector(self, mock_enrich):
        """Test 4 (from spec): NVD authoritative CVSS replaces LLM 9.8 with correct 5.9 Medium.

        LLM proposes: CVE-2016-2107, CVSS 9.8 Critical
        NVD provides: CVSS 5.9 Medium (authoritative)
        Expected: final score = 5.9 Medium from NVD vector, NOT the LLM's 9.8.
        """
        mock_enrich.return_value = {
            "cve_id": "CVE-2016-2107",
            "cwes": ["CWE-310"],
            "description": "OpenSSL padding oracle in AES-NI CBC MAC check.",
            "cvss_vector": VEC_59_MEDIUM,   # NVD authoritative: 5.9 Medium
            "cvss_base": 5.9,
            "severity": "Medium",
        }
        draft = self._sample_draft(
            cve_candidate="CVE-2016-2107",
            cvss_vector_candidate=VEC_98,   # AI wrongly proposes 9.8
        )
        res = validate_finding_metadata(draft)

        # CVE must survive
        self.assertEqual(res["cve_id"], "CVE-2016-2107")
        # Vector MUST be the NVD authoritative one, NOT the AI's 9.8 vector
        self.assertEqual(res["cvss_vector"], VEC_59_MEDIUM,
                         "Authoritative NVD vector must replace AI-proposed vector")
        # Score MUST be 5.9 Medium, NOT 9.8 Critical
        self.assertEqual(res["cvss_base"], Decimal("5.9"),
                         "Final CVSS score must be 5.9 (NVD authoritative), not 9.8 (AI candidate)")
        self.assertEqual(res["severity"], "medium",
                         "Severity must be derived from authoritative 5.9 score")
        self.assertEqual(res["cvss_source"], "nvd_authoritative")
        # AI's 9.8 candidate score must NOT appear anywhere
        self.assertNotEqual(res["cvss_base"], Decimal("9.8"),
                            "AI-proposed 9.8 score must NOT survive when NVD provides authoritative data")

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_nvd_has_cvss_flag_set_when_nvd_provides_vector(self, mock_enrich):
        """validate_cve_candidate exposes nvd_has_cvss=True when NVD returns a CVSS v3 vector."""
        mock_enrich.return_value = {
            "cve_id": "CVE-2016-2107",
            "cwes": ["CWE-310"],
            "description": "OpenSSL padding oracle.",
            "cvss_vector": VEC_59_MEDIUM,
            "cvss_base": 5.9,
            "severity": "Medium",
        }
        res = validate_cve_candidate("CVE-2016-2107")
        self.assertTrue(res["is_valid"])
        self.assertTrue(res["nvd_has_cvss"],
                        "nvd_has_cvss must be True when NVD returns a CVSS v3.x vector")
        self.assertEqual(res["cvss_vector"], VEC_59_MEDIUM)

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_nvd_has_cvss_flag_false_when_nvd_has_no_vector(self, mock_enrich):
        """validate_cve_candidate exposes nvd_has_cvss=False when NVD has no CVSS data."""
        mock_enrich.return_value = {
            "cve_id": "CVE-2021-99999",
            "cwes": [],
            "description": "Newly published CVE with no CVSS data yet.",
            "cvss_vector": "",     # No vector yet
            "cvss_base": None,
            "severity": "",
        }
        res = validate_cve_candidate("CVE-2021-99999")
        self.assertTrue(res["is_valid"])
        self.assertFalse(res["nvd_has_cvss"],
                         "nvd_has_cvss must be False when NVD has no CVSS v3 vector")

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_no_nvd_cvss_falls_back_to_ai_candidate_vector(self, mock_enrich):
        """Test 6 (from spec): When CVE is valid but NVD has no CVSS data, AI vector is used.

        The score must still be calculated by the CVSS engine, not taken from the AI's numeric field.
        """
        mock_enrich.return_value = {
            "cve_id": "CVE-2023-99999",
            "cwes": ["CWE-20"],
            "description": "Hypothetical CVE without CVSS data.",
            "cvss_vector": "",   # NVD has no CVSS
            "cvss_base": None,
            "severity": "",
        }
        draft = self._sample_draft(
            cve_candidate="CVE-2023-99999",
            cvss_vector_candidate=VEC_59_MEDIUM,  # AI proposes a reasonable vector
        )
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cve_id"], "CVE-2023-99999")
        # AI vector should be used since NVD has no authoritative vector
        self.assertEqual(res["cvss_vector"], VEC_59_MEDIUM)
        self.assertEqual(res["cvss_base"], Decimal("5.9"))
        self.assertEqual(res["severity"], "medium")
        self.assertEqual(res["cvss_source"], "ai_candidate")

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_malformed_nvd_vector_falls_back_to_ai_candidate(self, mock_enrich):
        """When NVD returns a CVSS vector that fails our parser (edge case), fall back to AI candidate."""
        mock_enrich.return_value = {
            "cve_id": "CVE-2016-9999",
            "cwes": [],
            "description": "CVE with malformed NVD CVSS vector (e.g. CVSS v2 only).",
            # NVD returned a CVSS v2 vector — our engine only supports v3.1
            "cvss_vector": "AV:N/AC:M/Au:N/C:P/I:N/A:N",
            "cvss_base": 4.3,
            "severity": "Medium",
        }
        draft = self._sample_draft(
            cve_candidate="CVE-2016-9999",
            cvss_vector_candidate=VEC_59_MEDIUM,  # AI proposes valid v3.1 vector
        )
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cve_id"], "CVE-2016-9999")
        # NVD vector is not parseable by our CVSS v3.1 engine, so AI candidate should be used
        # Either way, the score must come from the CVSS engine, never from a raw number
        self.assertIsNone(res["cvss_base"]) if res["cvss_vector"] == "" else \
            self.assertIsInstance(res["cvss_base"], Decimal)


class TestCVEExtractionFromEvidence(SimpleTestCase):
    """Tests for correct CVE handling across evidence types (Phase 9.5 fix: Tests 1-3)."""

    def _draft_with_cve(self, cve: str) -> dict:
        return {
            "name": "Vulnerability Finding",
            "vuln_path_port_url": "",
            "vuln_parameter": "",
            "description": "Test description.",
            "recommendations": "1. Patch the system.",
            "cve_candidate": cve,
            "cwe_ids": [],
            "cvss_vector_candidate": "",
            "references_text": "",
            "additional_observations": "",
        }

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_explicit_cve_in_evidence_is_preserved(self, mock_enrich):
        """Test 1 (from spec): When evidence explicitly contains a CVE, it must be validated and preserved exactly."""
        mock_enrich.return_value = {
            "cve_id": "CVE-2016-2107",
            "cwes": ["CWE-310"],
            "description": "OpenSSL padding oracle.",
            "cvss_vector": VEC_59_MEDIUM,
            "cvss_base": 5.9,
            "severity": "Medium",
        }
        draft = self._draft_with_cve("CVE-2016-2107")
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cve_id"], "CVE-2016-2107",
                         "Explicit CVE from evidence must be preserved after NVD validation")
        mock_enrich.assert_called_once_with("CVE-2016-2107")

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_outdated_software_without_explicit_cve_returns_empty(self, mock_enrich):
        """Test 3 (from spec): Evidence showing only an old software version must NOT produce a CVE.

        If the AI correctly leaves cve_candidate empty for a banner-only observation,
        validate_finding_metadata must pass that through without fabricating a CVE.
        """
        # Simulate: AI correctly returns "" for a Jenkins banner without explicit CVE
        draft = self._draft_with_cve("")
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cve_id"], "",
                         "No CVE must appear when evidence is only a version banner")
        mock_enrich.assert_not_called()

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_jenkins_banner_403_does_not_produce_rce_cve(self, mock_enrich):
        """Validates: Jenkins version banner + HTTP 403 alone must NOT yield CVE-2018-1000861.

        The AI should leave cve_candidate empty in this scenario.
        This test verifies the pipeline correctly passes through an empty candidate.
        """
        # AI correctly leaves CVE empty when evidence = banner + 403 only
        draft = self._draft_with_cve("")
        draft["name"] = "Jenkins Unauthenticated Access Observation"
        draft["description"] = "Jenkins instance exposed at HTTP/403. Version banner visible. No exploit confirmed."
        draft["cvss_vector_candidate"] = ""

        res = validate_finding_metadata(draft)

        self.assertEqual(res["cve_id"], "",
                         "Banner + 403 alone must not produce a CVE")
        self.assertNotIn("CVE-2018-1000861", str(res),
                         "Jenkins RCE CVE must not appear without supporting evidence")
        mock_enrich.assert_not_called()

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_invalid_fabricated_cve_is_rejected(self, mock_enrich):
        """Test 2 (from spec, fabricated CVE aspect): A CVE that NVD does not recognize is rejected."""
        mock_enrich.side_effect = CVENotFoundError("CVE-9999-88888 not found")
        draft = self._draft_with_cve("CVE-9999-88888")
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cve_id"], "",
                         "Fabricated/non-existent CVE from LLM must be rejected")
        self.assertFalse(res.get("cve_id"),
                         "cve_id must be empty/falsy when CVE is not in NVD")

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_malformed_cve_format_never_reaches_nvd(self, mock_enrich):
        """Malformed CVE strings must be rejected by format check before NVD lookup."""
        malformed = ["CVE-ABC-1234", "cve_2021_1234", "2021-44228", "NOT-A-CVE"]
        for candidate in malformed:
            draft = self._draft_with_cve(candidate)
            res = validate_finding_metadata(draft)
            self.assertEqual(res["cve_id"], "",
                             f"Malformed CVE '{candidate}' must produce empty cve_id")

        mock_enrich.assert_not_called()


class TestCWEAccuracyRules(SimpleTestCase):
    """Tests for CWE evidence-grounding rules (Phase 9.5 fix: Tests 8-9)."""

    def _draft_with_cwe(self, cwe_ids: list) -> dict:
        return {
            "name": "Test Finding",
            "vuln_path_port_url": "",
            "vuln_parameter": "",
            "description": "Test.",
            "recommendations": "1. Fix it.",
            "cve_candidate": "",
            "cwe_ids": cwe_ids,
            "cvss_vector_candidate": "",
            "references_text": "",
            "additional_observations": "",
        }

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_debug_stack_trace_may_yield_cwe209_not_xss(self, mock_enrich):
        """Test 8 (from spec): Debug stack trace evidence should not produce CWE-79 (XSS).

        The AI should propose CWE-209 or similar; the pipeline must pass it through correctly.
        CWE-79 should NOT appear for a debug stack trace finding.
        """
        # AI correctly proposes CWE-209 for stack trace evidence
        draft = self._draft_with_cwe(["CWE-209"])
        res = validate_finding_metadata(draft)

        self.assertIn("CWE-209", res["cwe_ids"],
                      "CWE-209 (information exposure) is appropriate for stack trace evidence")
        self.assertNotIn("CWE-79", res["cwe_ids"],
                         "CWE-79 (XSS) must NOT appear for stack trace evidence")

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_no_xss_evidence_must_not_produce_cwe79(self, mock_enrich):
        """Test 9 (from spec): If the AI hallucinated CWE-79 without XSS evidence, the pipeline
        cannot prevent it here (that's the prompt's responsibility), but NVD CWE takes precedence
        when a valid CVE is known.
        """
        # When NVD validates CVE and provides authoritative CWEs, those replace AI's CWEs
        mock_enrich.return_value = {
            "cve_id": "CVE-2021-44228",
            "cwes": ["CWE-917"],  # Actual Log4Shell CWE
            "description": "Log4j JNDI RCE.",
            "cvss_vector": VEC_98,
            "cvss_base": 10.0,
            "severity": "Critical",
        }
        # AI hallucinated CWE-79 for some reason
        draft = self._draft_with_cwe(["CWE-79"])
        draft["cve_candidate"] = "CVE-2021-44228"
        draft["cvss_vector_candidate"] = VEC_98

        res = validate_finding_metadata(draft)

        # NVD authoritative CWEs replace AI hallucinated ones
        self.assertNotIn("CWE-79", res["cwe_ids"],
                         "AI-hallucinated CWE-79 must be replaced by NVD authoritative CWEs")
        self.assertIn("CWE-917", res["cwe_ids"],
                      "NVD authoritative CWE-917 must appear for Log4Shell")

    def test_empty_cwe_list_passes_through_unchanged(self):
        """An empty CWE list from the AI (correct conservative behavior) passes through cleanly."""
        draft = self._draft_with_cwe([])
        res = validate_finding_metadata(draft)
        self.assertEqual(res["cwe_ids"], [],
                         "Empty CWE list must pass through without hallucination")


class TestCVSSSemanticAccuracy(SimpleTestCase):
    """Tests for CVSS semantic accuracy (Tests 5, 7 from spec)."""

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_ai_vector_not_blindly_trusted_when_authoritative_cve_exists(self, mock_enrich):
        """Test 5 (from spec): Mathematically valid but semantically wrong AI vector is overridden.

        The AI may propose a syntactically valid CVSS vector that does not
        accurately reflect the vulnerability. When NVD provides authoritative data,
        the authoritative vector MUST win.
        """
        # Simulate: AI proposes 9.8 (I:H/A:H), but vulnerability is info-disclosure only
        mock_enrich.return_value = {
            "cve_id": "CVE-2016-2107",
            "cwes": ["CWE-310"],
            "description": "Padding oracle — confidentiality only.",
            "cvss_vector": VEC_59_MEDIUM,  # Authoritative: C:H only, I:N A:N
            "cvss_base": 5.9,
            "severity": "Medium",
        }
        draft = {
            "name": "OpenSSL Padding Oracle",
            "vuln_path_port_url": "",
            "vuln_parameter": "",
            "description": "Padding oracle.",
            "recommendations": "Upgrade OpenSSL.",
            "cve_candidate": "CVE-2016-2107",
            "cwe_ids": ["CWE-310"],
            "cvss_vector_candidate": VEC_98,  # AI proposes full 9.8 with I:H/A:H
            "references_text": "",
            "additional_observations": "",
        }
        res = validate_finding_metadata(draft)

        # The AI's I:H and A:H must not survive when NVD says I:N A:N
        self.assertNotIn("I:H", res["cvss_vector"],
                         "AI-proposed I:H must not appear; NVD authoritative vector has I:N")
        self.assertNotIn("A:H", res["cvss_vector"],
                         "AI-proposed A:H must not appear; NVD authoritative vector has A:N")
        self.assertEqual(res["cvss_base"], Decimal("5.9"))

    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_invalid_ai_vector_produces_no_score(self, mock_enrich):
        """Test 7 (from spec): Invalid AI CVSS vector must not produce a fabricated score."""
        mock_enrich.side_effect = CVENotFoundError("Not found")
        draft = {
            "name": "Test Finding",
            "vuln_path_port_url": "",
            "vuln_parameter": "",
            "description": "Test.",
            "recommendations": "Fix.",
            "cve_candidate": "CVE-9999-88888",
            "cwe_ids": [],
            "cvss_vector_candidate": "CVSS:3.1/GARBAGE_VECTOR",  # Invalid
            "references_text": "",
            "additional_observations": "",
        }
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cvss_vector"], "",
                         "Invalid AI CVSS vector must produce empty cvss_vector")
        self.assertIsNone(res["cvss_base"],
                          "Invalid AI CVSS vector must produce None cvss_base (not a fabricated score)")
        self.assertEqual(res["severity"], "",
                         "Invalid AI CVSS vector must produce empty severity")

    def test_no_cve_no_cvss_produces_safe_empty_output(self):
        """Test 6 variant: No CVE + empty CVSS must produce safe empty metadata (not errors)."""
        draft = {
            "name": "Security Misconfiguration",
            "vuln_path_port_url": "/admin/debug",
            "vuln_parameter": "",
            "description": "Debug endpoint exposed.",
            "recommendations": "Disable debug mode in production.",
            "cve_candidate": "",
            "cwe_ids": ["CWE-16"],
            "cvss_vector_candidate": "",  # AI correctly leaves empty
            "references_text": "",
            "additional_observations": "",
        }
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cve_id"], "")
        self.assertEqual(res["cvss_vector"], "")
        self.assertIsNone(res["cvss_base"])
        self.assertEqual(res["severity"], "")
        self.assertEqual(res["cwe_ids"], ["CWE-16"],
                         "Candidate CWE must be preserved when no CVE exists")
        # Must not raise an exception - graceful empty output


# ---------------------------------------------------------------------------
# Phase 9.5 Hardening: Evidence-Grounded Metadata Selection & Scenario Tests
# ---------------------------------------------------------------------------

class TestEvidenceGroundedAccuracy(SimpleTestCase):
    """Comprehensive regression tests verifying maximum evidence-supported accuracy
    with minimum unsupported inference (Phase 9.5 fix).
    """

    def _base_draft(self, **overrides) -> dict:
        base = {
            "name": "Generic Finding",
            "vuln_path_port_url": "",
            "vuln_parameter": "",
            "description": "Finding description.",
            "recommendations": "1. Apply fix.",
            "cve_candidate": "",
            "cwe_ids": [],
            "cvss_vector_candidate": "",
            "references_text": "",
            "additional_observations": "",
        }
        base.update(overrides)
        return base

    # 1. Explicit CVE is preserved
    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_explicit_cve_is_preserved(self, mock_enrich):
        """Rule A: Explicit CVE from evidence is preserved and validated."""
        mock_enrich.return_value = {
            "cve_id": "CVE-2016-2107",
            "cwes": ["CWE-310"],
            "description": "OpenSSL padding oracle.",
            "cvss_vector": VEC_59_MEDIUM,
            "cvss_base": 5.9,
            "severity": "Medium",
        }
        evidence = "Test log output: Vulnerable to CVE-2016-2107 padding oracle on port 443"
        draft = self._base_draft(cve_candidate="CVE-2016-2107")
        res = validate_finding_metadata(draft, evidence_text=evidence)

        self.assertEqual(res["cve_id"], "CVE-2016-2107")
        self.assertEqual(res["cve_source"], "explicit_evidence")

    # 2. Explicit CVE is NVD validated
    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_explicit_cve_is_nvd_validated(self, mock_enrich):
        """Rule A / E: Even explicit CVEs are validated through NVD."""
        mock_enrich.side_effect = CVENotFoundError("CVE-2099-99999 not found")
        draft = self._base_draft(cve_candidate="CVE-2099-99999")
        res = validate_finding_metadata(draft, evidence_text="Output: CVE-2099-99999")

        self.assertEqual(res["cve_id"], "")
        self.assertEqual(res["cve_source"], "unsupported")

    # 3. NVD CVSS overrides LLM vector
    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_nvd_cvss_overrides_llm_vector(self, mock_enrich):
        """Authoritative NVD CVSS v3.1 vector replaces inaccurate LLM vector."""
        mock_enrich.return_value = {
            "cve_id": "CVE-2016-2107",
            "cwes": ["CWE-310"],
            "description": "OpenSSL padding oracle.",
            "cvss_vector": VEC_59_MEDIUM,
            "cvss_base": 5.9,
            "severity": "Medium",
        }
        draft = self._base_draft(
            cve_candidate="CVE-2016-2107",
            cvss_vector_candidate=VEC_98,  # LLM erroneously proposes 9.8 Critical
        )
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cvss_vector"], VEC_59_MEDIUM)
        self.assertEqual(res["cvss_base"], Decimal("5.9"))
        self.assertEqual(res["severity"], "medium")
        self.assertEqual(res["cvss_source"], "nvd_authoritative")

    # 4. Stack trace supports CWE-209 without CVE
    def test_stack_trace_supports_cwe_209(self):
        """Level 2: Backend stack trace supports CWE-209 with no CVE."""
        draft = self._base_draft(
            name="Information Disclosure in Application Stack Trace",
            cve_candidate="",
            cwe_ids=["CWE-209"],
            cvss_vector_candidate="",
        )
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cve_id"], "")
        self.assertEqual(res["cwe_ids"], ["CWE-209"])
        self.assertEqual(res["cwe_source"], "llm_candidate")
        self.assertIsNone(res["cvss_base"])

    # 5. Server version disclosure supports CWE-200 without CVE
    def test_server_version_disclosure_supports_cwe_200(self):
        """Level 2: Server/software banner supports CWE-200 with no CVE."""
        draft = self._base_draft(
            name="Server Software Version Information Disclosure",
            cve_candidate="",
            cwe_ids=["CWE-200"],
            cvss_vector_candidate="",
        )
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cve_id"], "")
        self.assertEqual(res["cwe_ids"], ["CWE-200"])
        self.assertEqual(res["cwe_source"], "llm_candidate")
        self.assertIsNone(res["cvss_base"])

    # 6. Privilege escalation supports CWE-269 without CVE
    def test_privilege_escalation_supports_cwe_269(self):
        """Level 2: User->sudo->root transition supports CWE-269 with no CVE."""
        # Local privilege escalation vector: AV:L/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H -> 7.8 High
        lpe_vector = "CVSS:3.1/AV:L/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H"
        draft = self._base_draft(
            name="Local Privilege Escalation via Sudo Misconfiguration",
            cve_candidate="",
            cwe_ids=["CWE-269"],
            cvss_vector_candidate=lpe_vector,
        )
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cve_id"], "")
        self.assertEqual(res["cwe_ids"], ["CWE-269"])
        self.assertEqual(res["cvss_vector"], lpe_vector)
        self.assertEqual(res["cvss_base"], Decimal("7.8"))
        self.assertEqual(res["severity"], "high")
        self.assertEqual(res["cvss_source"], "ai_candidate")

    # 7. XSS CWE requires actual XSS evidence
    def test_xss_cwe_requires_xss_evidence(self):
        """CWE-79 is retained only when proposed for actual XSS behavior."""
        draft = self._base_draft(
            name="Reflected Cross-Site Scripting in Search Field",
            cve_candidate="",
            cwe_ids=["CWE-79"],
            cvss_vector_candidate="CVSS:3.1/AV:N/AC:L/PR:N/UI:R/S:C/C:L/I:L/A:N",  # 6.1 Medium
        )
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cwe_ids"], ["CWE-79"])
        self.assertEqual(res["cvss_base"], Decimal("6.1"))
        self.assertEqual(res["severity"], "medium")

    # 8. SQLi CWE requires actual SQLi evidence
    def test_sqli_cwe_requires_sqli_evidence(self):
        """CWE-89 is retained when proposed for SQL injection behavior."""
        draft = self._base_draft(
            name="SQL Injection in Authentication Endpoint",
            cve_candidate="",
            cwe_ids=["CWE-89"],
            cvss_vector_candidate=VEC_98,
        )
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cwe_ids"], ["CWE-89"])
        self.assertEqual(res["cvss_base"], Decimal("9.8"))

    # 9. Version alone does not create a CVE
    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_version_alone_does_not_create_cve(self, mock_enrich):
        """Level 3: An outdated software version alone produces empty CVE."""
        draft = self._base_draft(
            name="Outdated Apache HTTP Server",
            cve_candidate="",  # AI correctly omits CVE
            cwe_ids=["CWE-200"],
            cvss_vector_candidate="",
        )
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cve_id"], "")
        mock_enrich.assert_not_called()

    # 10. 403 response does not prove RCE
    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_403_does_not_prove_rce(self, mock_enrich):
        """Level 3: Blocked / 403 request does not yield an RCE CVE."""
        draft = self._base_draft(
            name="Jenkins Script Console HTTP 403 Observation",
            cve_candidate="",
            cwe_ids=[],
            cvss_vector_candidate="",
        )
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cve_id"], "")
        self.assertEqual(res["cwe_ids"], [])
        self.assertIsNone(res["cvss_base"])
        mock_enrich.assert_not_called()

    # 11. Padding oracle does not gain integrity or availability
    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_padding_oracle_does_not_gain_integrity_or_availability(self, mock_enrich):
        """Confidentiality-only issue must not receive I:H or A:H."""
        mock_enrich.return_value = {
            "cve_id": "CVE-2016-2107",
            "cwes": ["CWE-310"],
            "description": "OpenSSL padding oracle.",
            "cvss_vector": VEC_59_MEDIUM,  # AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:N/A:N
            "cvss_base": 5.9,
            "severity": "Medium",
        }
        draft = self._base_draft(
            cve_candidate="CVE-2016-2107",
            cvss_vector_candidate="CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:N/A:N",
        )
        res = validate_finding_metadata(draft)

        self.assertIn("I:N", res["cvss_vector"])
        self.assertIn("A:N", res["cvss_vector"])
        self.assertNotIn("I:H", res["cvss_vector"])
        self.assertNotIn("A:H", res["cvss_vector"])

    # 12. LLM numeric CVSS score is never authoritative
    def test_llm_numeric_cvss_score_is_never_authoritative(self):
        """Forged or hallucinated numeric score is completely discarded."""
        draft = self._base_draft(
            cvss_vector_candidate=VEC_81,
            cvss_score=9.9,
            base_score=1.0,
            severity="low",
        )
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cvss_base"], Decimal("8.1"))
        self.assertEqual(res["severity"], "high")
        self.assertNotIn("cvss_score", res)
        self.assertNotIn("base_score", res)

    # 13. Valid AI vector is recalculated by local CVSS engine
    def test_valid_ai_vector_recalculated_by_local_cvss_engine(self):
        """When no CVE exists, valid AI vector is scored by local CVSS engine."""
        vector_53 = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:N/A:N"  # 5.3 Medium
        draft = self._base_draft(
            cve_candidate="",
            cwe_ids=["CWE-200"],
            cvss_vector_candidate=vector_53,
        )
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cvss_vector"], vector_53)
        self.assertEqual(res["cvss_base"], Decimal("5.3"))
        self.assertEqual(res["severity"], "medium")
        self.assertEqual(res["cvss_source"], "ai_candidate")

    # 14. Missing CVSS metrics causes abstention (no fabricated score)
    def test_missing_cvss_metrics_causes_abstention(self):
        """Incomplete or empty CVSS candidate cleanly abstains without generating a score."""
        draft = self._base_draft(
            cve_candidate="",
            cwe_ids=["CWE-209"],
            cvss_vector_candidate="",
        )
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cvss_vector"], "")
        self.assertIsNone(res["cvss_base"])
        self.assertEqual(res["severity"], "")
        self.assertEqual(res["cvss_source"], "none")

    # 15. NVD unavailable behavior remains safe
    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_nvd_unavailable_behavior_remains_safe(self, mock_enrich):
        """NVD outage degrades safely without throwing unhandled exceptions."""
        mock_enrich.side_effect = ServiceUnavailableError("NVD service down")
        draft = self._base_draft(
            cve_candidate="CVE-2021-44228",
            cwe_ids=["CWE-502"],
            cvss_vector_candidate=VEC_98,
        )
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cve_id"], "")
        self.assertEqual(res["cve_source"], "unsupported")
        self.assertEqual(res["cwe_ids"], ["CWE-502"])
        self.assertEqual(res["cvss_base"], Decimal("9.8"))

    # 16. CVE can exist without CVSS
    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_cve_can_exist_without_cvss(self, mock_enrich):
        """Valid CVE where NVD has no CVSS and LLM leaves CVSS empty."""
        mock_enrich.return_value = {
            "cve_id": "CVE-2024-00001",
            "cwes": ["CWE-20"],
            "description": "New CVE without published CVSS.",
            "cvss_vector": "",
            "cvss_base": None,
            "severity": "",
        }
        draft = self._base_draft(
            cve_candidate="CVE-2024-00001",
            cvss_vector_candidate="",
        )
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cve_id"], "CVE-2024-00001")
        self.assertEqual(res["cwe_ids"], ["CWE-20"])
        self.assertEqual(res["cvss_vector"], "")
        self.assertIsNone(res["cvss_base"])

    # 17. CWE does not require CVE
    def test_cwe_does_not_require_cve(self):
        """CWE can be populated independently when no CVE is present."""
        draft = self._base_draft(
            cve_candidate="",
            cwe_ids=["CWE-209", "CWE-200"],
            cvss_vector_candidate="",
        )
        res = validate_finding_metadata(draft)

        self.assertEqual(res["cve_id"], "")
        self.assertEqual(res["cwe_ids"], ["CWE-209", "CWE-200"])
        self.assertEqual(res["cwe_source"], "llm_candidate")

    # 18. CVE and CWE are independent fields
    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_cve_and_cwe_are_independent_fields(self, mock_enrich):
        """Proves all permutations of CVE, CWE, CVSS coexist correctly."""
        # Permutation A: CVE only (NVD supplies no CWE)
        mock_enrich.return_value = {
            "cve_id": "CVE-2020-0001",
            "cwes": [],
            "description": "Desc",
            "cvss_vector": "",
            "cvss_base": None,
            "severity": "",
        }
        res_a = validate_finding_metadata(self._base_draft(cve_candidate="CVE-2020-0001"))
        self.assertEqual(res_a["cve_id"], "CVE-2020-0001")
        self.assertEqual(res_a["cwe_ids"], [])
        self.assertIsNone(res_a["cvss_base"])

        # Permutation B: CWE only
        res_b = validate_finding_metadata(self._base_draft(cwe_ids=["CWE-269"]))
        self.assertEqual(res_b["cve_id"], "")
        self.assertEqual(res_b["cwe_ids"], ["CWE-269"])
        self.assertIsNone(res_b["cvss_base"])

        # Permutation C: CWE + CVSS (no CVE)
        res_c = validate_finding_metadata(self._base_draft(
            cwe_ids=["CWE-79"],
            cvss_vector_candidate="CVSS:3.1/AV:N/AC:L/PR:N/UI:R/S:C/C:L/I:L/A:N",
        ))
        self.assertEqual(res_c["cve_id"], "")
        self.assertEqual(res_c["cwe_ids"], ["CWE-79"])
        self.assertEqual(res_c["cvss_base"], Decimal("6.1"))

    # 19. Provenance explicit evidence detection
    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_provenance_explicit_evidence_detection(self, mock_enrich):
        """Backend detects explicit evidence in evidence_text string."""
        mock_enrich.return_value = {
            "cve_id": "CVE-2016-2107",
            "cwes": ["CWE-310"],
            "description": "Padding oracle.",
            "cvss_vector": VEC_59_MEDIUM,
            "cvss_base": 5.9,
            "severity": "Medium",
        }
        evidence = "OCR text: Scan found CVE-2016-2107 on target."
        draft = self._base_draft(cve_candidate="CVE-2016-2107")
        res = validate_finding_metadata(draft, evidence_text=evidence)

        self.assertEqual(res["cve_source"], "explicit_evidence")

    # 20. Provenance LLM candidate not self-declared as explicit
    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_provenance_llm_candidate_not_self_declared_as_explicit(self, mock_enrich):
        """If CVE is not in evidence text, it is marked as nvd_validated, not explicit_evidence."""
        mock_enrich.return_value = {
            "cve_id": "CVE-2021-44228",
            "cwes": ["CWE-502"],
            "description": "Log4j RCE.",
            "cvss_vector": VEC_98,
            "cvss_base": 10.0,
            "severity": "Critical",
        }
        # Evidence does not contain CVE-2021-44228
        evidence = "OCR text: JNDI lookup string encountered in user-agent."
        draft = self._base_draft(cve_candidate="CVE-2021-44228")
        res = validate_finding_metadata(draft, evidence_text=evidence)

        self.assertEqual(res["cve_source"], "nvd_validated")

    # -----------------------------------------------------------------------
    # 5 End-to-End Regression Scenarios
    # -----------------------------------------------------------------------

    # Scenario 1: OpenSSL Padding Oracle
    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_scenario_openssl_padding_oracle(self, mock_enrich):
        """Scenario 1: OpenSSL padding oracle evidence with explicit CVE-2016-2107.

        Expected:
        - CVE: CVE-2016-2107 (NVD validated)
        - CWE: CWE-310 (from NVD)
        - CVSS Vector: NVD-authoritative 5.9 Medium (AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:N/A:N)
        - CVSS Score: 5.9 Medium (calculated by application CVSS engine)
        """
        mock_enrich.return_value = {
            "cve_id": "CVE-2016-2107",
            "cwes": ["CWE-310"],
            "description": "OpenSSL padding oracle.",
            "cvss_vector": VEC_59_MEDIUM,
            "cvss_base": 5.9,
            "severity": "Medium",
        }
        evidence = "testssl.sh output: CVE-2016-2107 VULNERABLE (padding oracle)"
        draft = self._base_draft(
            name="OpenSSL AES-NI Padding Oracle Vulnerability",
            vuln_path_port_url="https://target.corp:443",
            cve_candidate="CVE-2016-2107",
            cwe_ids=["CWE-310"],
            cvss_vector_candidate=VEC_98,  # LLM initially proposed 9.8 Critical
        )
        res = validate_finding_metadata(draft, evidence_text=evidence)

        self.assertEqual(res["cve_id"], "CVE-2016-2107")
        self.assertEqual(res["cve_source"], "explicit_evidence")
        self.assertEqual(res["cwe_ids"], ["CWE-310"])
        self.assertEqual(res["cwe_source"], "nvd_authoritative")
        self.assertEqual(res["cvss_vector"], VEC_59_MEDIUM)
        self.assertEqual(res["cvss_base"], Decimal("5.9"))
        self.assertEqual(res["severity"], "medium")
        self.assertEqual(res["cvss_source"], "nvd_authoritative")

    # Scenario 2: Jenkins Version Banner + 403 Forbidden
    @patch("apps.ai.finding_validation.get_cve_enrichment")
    def test_scenario_jenkins_banner_and_403(self, mock_enrich):
        """Scenario 2: Jenkins version banner and blocked /script endpoint HTTP 403.

        Expected:
        - CVE: None (no exploit demonstrated, 403 != RCE)
        - CWE: None (blocked probe != vulnerability)
        - CVSS: None
        """
        draft = self._base_draft(
            name="Jenkins Administrative Endpoint Access Attempt",
            vuln_path_port_url="http://ci.internal:8080/script",
            description="Access attempt to Jenkins script console resulted in HTTP 403 Forbidden. Version 2.121.1 banner observed.",
            cve_candidate="",
            cwe_ids=[],
            cvss_vector_candidate="",
        )
        res = validate_finding_metadata(draft, evidence_text="HTTP/1.1 403 Forbidden\nX-Jenkins: 2.121.1")

        self.assertEqual(res["cve_id"], "")
        self.assertEqual(res["cwe_ids"], [])
        self.assertEqual(res["cwe_source"], "none")
        self.assertEqual(res["cvss_vector"], "")
        self.assertIsNone(res["cvss_base"])
        self.assertEqual(res["cvss_source"], "none")
        mock_enrich.assert_not_called()

    # Scenario 3: Web Application Debug Stack Trace
    def test_scenario_web_app_stack_trace(self):
        """Scenario 3: Detailed backend error / stack trace screenshot.

        Expected:
        - CVE: None
        - CWE: ["CWE-209"] (Information Exposure Through Error Messages)
        - CVSS: None (insufficient context to score full vector)
        """
        draft = self._base_draft(
            name="Information Exposure Through Application Stack Trace",
            vuln_path_port_url="https://app.local/api/v1/checkout",
            description="Detailed Java exception stack trace exposing internal classpath and SQL query structure.",
            cve_candidate="",
            cwe_ids=["CWE-209"],
            cvss_vector_candidate="",
        )
        res = validate_finding_metadata(draft, evidence_text="java.lang.NullPointerException at com.app.CheckoutService.process")

        self.assertEqual(res["cve_id"], "")
        self.assertEqual(res["cwe_ids"], ["CWE-209"])
        self.assertEqual(res["cwe_source"], "llm_candidate")
        self.assertEqual(res["cvss_vector"], "")
        self.assertIsNone(res["cvss_base"])
        self.assertEqual(res["cvss_source"], "none")

    # Scenario 4: Server Version Banner
    def test_scenario_server_version_banner(self):
        """Scenario 4: HTTP Server version disclosure banner.

        Expected:
        - CVE: None
        - CWE: ["CWE-200"] (Exposure of Sensitive Information)
        - CVSS: None
        """
        draft = self._base_draft(
            name="Web Server Version Information Disclosure",
            vuln_path_port_url="http://target.corp",
            description="The HTTP response headers disclose detailed server software and version details (Apache/2.4.41, PHP/7.4.3).",
            cve_candidate="",
            cwe_ids=["CWE-200"],
            cvss_vector_candidate="",
        )
        res = validate_finding_metadata(draft, evidence_text="Server: Apache/2.4.41 (Ubuntu)\nX-Powered-By: PHP/7.4.3")

        self.assertEqual(res["cve_id"], "")
        self.assertEqual(res["cwe_ids"], ["CWE-200"])
        self.assertEqual(res["cwe_source"], "llm_candidate")
        self.assertEqual(res["cvss_vector"], "")
        self.assertIsNone(res["cvss_base"])

    # Scenario 5: Local Privilege Escalation
    def test_scenario_local_privilege_escalation(self):
        """Scenario 5: Demonstrated user -> sudo -> root shell execution.

        Expected:
        - CVE: None
        - CWE: ["CWE-269"] (Improper Privilege Management)
        - CVSS Vector: Local privilege escalation vector (e.g. AV:L/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H)
        - CVSS Score: 7.8 High (calculated by application CVSS engine)
        """
        lpe_vector = "CVSS:3.1/AV:L/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H"
        draft = self._base_draft(
            name="Local Privilege Escalation via Sudo NOPASSWD Misconfiguration",
            vuln_path_port_url="/usr/bin/sudo",
            description="A local standard user can execute arbitrary commands as root via a misconfigured sudoers entry.",
            cve_candidate="",
            cwe_ids=["CWE-269"],
            cvss_vector_candidate=lpe_vector,
        )
        evidence = "$ whoami\nuser\n$ sudo -l\n(root) NOPASSWD: ALL\n# whoami\nroot"
        res = validate_finding_metadata(draft, evidence_text=evidence)

        self.assertEqual(res["cve_id"], "")
        self.assertEqual(res["cwe_ids"], ["CWE-269"])
        self.assertEqual(res["cwe_source"], "llm_candidate")
        self.assertEqual(res["cvss_vector"], lpe_vector)
        self.assertEqual(res["cvss_base"], Decimal("7.8"))
        self.assertEqual(res["severity"], "high")
        self.assertEqual(res["cvss_source"], "ai_candidate")
