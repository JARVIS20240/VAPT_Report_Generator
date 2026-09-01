"""Unit tests for AI Finding Response Parser and Normalizer (Phase 9.5, Piece 9.5.5)."""
from __future__ import annotations

from unittest.mock import patch

from django.test import SimpleTestCase

from apps.ai.finding_parser import (
    FindingJSONDecodeError,
    FindingParseError,
    FindingSchemaError,
    parse_generate_finding_response,
)


class TestFindingParser(SimpleTestCase):
    """Test suite for parse_generate_finding_response."""

    def test_valid_plain_json_parses(self):
        """TEST 11: Valid plain JSON string parses successfully."""
        raw = '{"name": "SQL Injection in Login", "description": "Vulnerable endpoint."}'
        result = parse_generate_finding_response(raw)

        self.assertEqual(result["name"], "SQL Injection in Login")
        self.assertEqual(result["description"], "Vulnerable endpoint.")
        self.assertEqual(result["cwe_ids"], [])
        self.assertEqual(result["cve_candidate"], "")

    def test_valid_fenced_json_parses(self):
        """TEST 12: Valid JSON wrapped in ```json ... ``` code fence parses successfully."""
        raw = """```json
{
  "name": "SQL Injection",
  "description": "SQLi discovered in user parameter."
}
```"""
        result = parse_generate_finding_response(raw)
        self.assertEqual(result["name"], "SQL Injection")
        self.assertEqual(result["description"], "SQLi discovered in user parameter.")

    def test_fenced_json_without_language_tag_parses(self):
        """TEST 13: Fenced JSON without language marker (``` ... ```) parses successfully."""
        raw = """```
{
  "name": "Reflected XSS",
  "vuln_path_port_url": "/search"
}
```"""
        result = parse_generate_finding_response(raw)
        self.assertEqual(result["name"], "Reflected XSS")
        self.assertEqual(result["vuln_path_port_url"], "/search")

    def test_surrounding_whitespace_is_stripped(self):
        """TEST 14: Surrounding whitespace around the response or within fences is stripped."""
        raw = "   \n\n  ```json\n  {\n    \"name\": \"IDOR in Profile\"  \n  }\n  ```  \n\n "
        result = parse_generate_finding_response(raw)
        self.assertEqual(result["name"], "IDOR in Profile")

    def test_missing_fields_receive_defaults(self):
        """TEST 15: Missing schema fields receive safe default values ("" and [])."""
        raw = "{}"
        result = parse_generate_finding_response(raw)

        expected = {
            "name": "",
            "vuln_path_port_url": "",
            "vuln_parameter": "",
            "description": "",
            "recommendations": "",
            "cve_candidate": "",
            "cwe_ids": [],
            "cvss_vector_candidate": "",
            "references_text": "",
            "additional_observations": "",
        }
        self.assertEqual(result, expected)

    def test_extra_fields_are_discarded(self):
        """TEST 16: Extra or unrecognized fields in JSON are safely discarded."""
        raw = """{
            "name": "Command Injection",
            "unknown_field": "secret_value",
            "cvss_score": 9.8,
            "severity": "Critical",
            "model_metadata": {"tokens": 100}
        }"""
        result = parse_generate_finding_response(raw)

        self.assertIn("name", result)
        self.assertNotIn("unknown_field", result)
        self.assertNotIn("cvss_score", result)
        self.assertNotIn("severity", result)
        self.assertNotIn("model_metadata", result)

    def test_string_fields_are_stripped(self):
        """TEST 17: String fields have leading and trailing whitespace stripped."""
        raw = """{
            "name": "   SSRF in Webhook   ",
            "vuln_path_port_url": "  /api/v1/webhook  ",
            "vuln_parameter": "  url  ",
            "description": "  Allows internal network port scanning.  ",
            "recommendations": "  1. Restrict outbound requests.  "
        }"""
        result = parse_generate_finding_response(raw)

        self.assertEqual(result["name"], "SSRF in Webhook")
        self.assertEqual(result["vuln_path_port_url"], "/api/v1/webhook")
        self.assertEqual(result["vuln_parameter"], "url")
        self.assertEqual(result["description"], "Allows internal network port scanning.")
        self.assertEqual(result["recommendations"], "1. Restrict outbound requests.")

    def test_cwe_ids_list_is_accepted_and_stripped(self):
        """TEST 18: cwe_ids list preserves order and strips individual string elements."""
        raw = '{"cwe_ids": ["  CWE-89  ", " CWE-200 ", "CWE-79"]}'
        result = parse_generate_finding_response(raw)

        self.assertEqual(result["cwe_ids"], ["CWE-89", "CWE-200", "CWE-79"])

    def test_invalid_cwe_ids_type_raises_schema_error(self):
        """TEST 19: Non-list cwe_ids or list containing non-strings raises FindingSchemaError."""
        # Non-list cwe_ids (string)
        with self.assertRaises(FindingSchemaError) as ctx:
            parse_generate_finding_response('{"cwe_ids": "CWE-89"}')
        self.assertIn("cwe_ids", str(ctx.exception))

        # List containing non-string items (integer)
        with self.assertRaises(FindingSchemaError) as ctx:
            parse_generate_finding_response('{"cwe_ids": [89]}')
        self.assertIn("cwe_ids", str(ctx.exception))

    def test_invalid_string_field_types_raise_schema_error(self):
        """TEST 20: Non-string, non-list values in expected string fields raise FindingSchemaError."""
        # name as integer — not a list-coercible field
        with self.assertRaises(FindingSchemaError) as ctx:
            parse_generate_finding_response('{"name": 12345}')
        self.assertIn("name", str(ctx.exception))

        # recommendations as dict — dict is never coercible
        with self.assertRaises(FindingSchemaError) as ctx:
            parse_generate_finding_response('{"recommendations": {"step1": "Fix it."}}')
        self.assertIn("recommendations", str(ctx.exception))

        # description as integer — integer is never coercible
        with self.assertRaises(FindingSchemaError) as ctx:
            parse_generate_finding_response('{"description": 42}')
        self.assertIn("description", str(ctx.exception))

    def test_list_recommendations_coerced_to_joined_string(self):
        """TEST 20b: recommendations returned as list-of-strings (real model drift) is coerced to a newline-joined string."""
        raw = '{"recommendations": ["1. Use parameterized queries.", "2. Implement WAF.", "3. Patch the library."]}'
        result = parse_generate_finding_response(raw)
        self.assertEqual(
            result["recommendations"],
            "1. Use parameterized queries.\n2. Implement WAF.\n3. Patch the library.",
        )

    def test_list_description_coerced_to_joined_string(self):
        """TEST 20c: description returned as list-of-strings is coerced to a newline-joined string."""
        raw = '{"description": ["First sentence.", "Second sentence."]}'
        result = parse_generate_finding_response(raw)
        self.assertEqual(result["description"], "First sentence.\nSecond sentence.")

    def test_list_with_non_string_elements_raises_schema_error(self):
        """TEST 20d: A list containing non-string elements in a coercible field raises FindingSchemaError."""
        with self.assertRaises(FindingSchemaError):
            parse_generate_finding_response('{"recommendations": ["Fix it.", 42]}')

    def test_top_level_json_array_raises_schema_error(self):
        """TEST 21: Top-level JSON array raises FindingSchemaError."""
        with self.assertRaises(FindingSchemaError) as ctx:
            parse_generate_finding_response('[{"name": "Finding 1"}]')
        self.assertIn("object/dict", str(ctx.exception))

    def test_top_level_json_scalar_raises_schema_error(self):
        """TEST 22: Top-level JSON scalar (string, integer, boolean, null) raises FindingSchemaError."""
        with self.assertRaises(FindingSchemaError):
            parse_generate_finding_response('"Just a string"')

        with self.assertRaises(FindingSchemaError):
            parse_generate_finding_response("12345")

        with self.assertRaises(FindingSchemaError):
            parse_generate_finding_response("null")

    def test_invalid_json_raises_json_decode_error(self):
        """TEST 23: Malformed JSON or non-JSON natural language raises FindingJSONDecodeError."""
        raw_garbage = """Here is your finding:
I think this is a SQL injection.
Hope this helps!"""
        with self.assertRaises(FindingJSONDecodeError) as ctx:
            parse_generate_finding_response(raw_garbage)
        self.assertIn("Failed to decode JSON", str(ctx.exception))

    def test_empty_response_raises_parse_error(self):
        """TEST 24: Empty or whitespace-only response text raises FindingParseError."""
        with self.assertRaises(FindingParseError):
            parse_generate_finding_response("")

        with self.assertRaises(FindingParseError):
            parse_generate_finding_response("   \n\t   ")

    def test_non_string_input_raises_parse_error(self):
        """TEST 25: Non-string input raises FindingParseError."""
        with self.assertRaises(FindingParseError) as ctx:
            parse_generate_finding_response(None)  # type: ignore
        self.assertIn("Expected response_text to be a string", str(ctx.exception))

        with self.assertRaises(FindingParseError):
            parse_generate_finding_response({"name": "dict input"})  # type: ignore

    def test_cve_candidate_is_preserved_as_untrusted_candidate(self):
        """TEST 26: CVE candidate string is preserved without external validation."""
        raw = '{"cve_candidate": "CVE-2021-44228"}'
        result = parse_generate_finding_response(raw)
        self.assertEqual(result["cve_candidate"], "CVE-2021-44228")

    def test_cvss_vector_candidate_is_preserved_as_untrusted_candidate(self):
        """TEST 27: CVSS vector candidate string is preserved without score calculation."""
        raw = '{"cvss_vector_candidate": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"}'
        result = parse_generate_finding_response(raw)
        self.assertEqual(
            result["cvss_vector_candidate"],
            "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
        )

    @patch("apps.cvss.services.score", side_effect=AssertionError("CVSS score service must not be called!"))
    def test_no_cvss_calculation_performed(self, mock_score):
        """TEST 28: Proves CVSS calculation service is NOT invoked during JSON parsing."""
        raw = '{"cvss_vector_candidate": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"}'
        result = parse_generate_finding_response(raw)
        self.assertEqual(
            result["cvss_vector_candidate"],
            "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
        )
        mock_score.assert_not_called()

    @patch(
        "apps.enrichment.services_nvd.get_cve_enrichment",
        side_effect=AssertionError("NVD service must not be called!"),
    )
    def test_no_nvd_cve_lookup_performed(self, mock_nvd):
        """TEST 29: Proves NVD CVE lookup service is NOT invoked during JSON parsing."""
        raw = '{"cve_candidate": "CVE-2021-44228"}'
        result = parse_generate_finding_response(raw)
        self.assertEqual(result["cve_candidate"], "CVE-2021-44228")
        mock_nvd.assert_not_called()

    def test_llm_numeric_cvss_fields_ignored(self):
        """TEST 30: LLM numeric CVSS score fields are ignored and excluded from output schema."""
        raw = """{
            "name": "Log4j RCE",
            "cvss_score": 10.0,
            "base_score": 10.0,
            "cvss": 10.0,
            "severity": "Critical"
        }"""
        result = parse_generate_finding_response(raw)
        self.assertEqual(result["name"], "Log4j RCE")
        self.assertNotIn("cvss_score", result)
        self.assertNotIn("base_score", result)
        self.assertNotIn("cvss", result)
        self.assertNotIn("severity", result)

    def test_normalized_schema_exact_keys(self):
        """TEST 31: Normalized output dictionary contains exactly the 10 supported schema fields."""
        result = parse_generate_finding_response("{}")
        expected_keys = {
            "name",
            "vuln_path_port_url",
            "vuln_parameter",
            "description",
            "recommendations",
            "cve_candidate",
            "cwe_ids",
            "cvss_vector_candidate",
            "references_text",
            "additional_observations",
        }
        self.assertEqual(set(result.keys()), expected_keys)
        self.assertEqual(len(result), 10)

    def test_realistic_vapt_example_end_to_end(self):
        """TEST 32: Verify comprehensive realistic VAPT example from Phase 9.5.5 specification."""
        raw = """```json
{
  "name": "  SQL Injection in Login  ",
  "vuln_path_port_url": " /api/login ",
  "vuln_parameter": " username ",
  "description": " The application appears vulnerable based on the supplied evidence. ",
  "recommendations": "1. Use parameterized queries.",
  "cve_candidate": "CVE-2021-44228",
  "cwe_ids": [" CWE-89 "],
  "cvss_vector_candidate": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
  "references_text": "",
  "additional_observations": " Evidence #1 shows the affected endpoint. ",
  "cvss_score": 9.8,
  "random_field": "ignore me"
}
```"""
        result = parse_generate_finding_response(raw)

        expected = {
            "name": "SQL Injection in Login",
            "vuln_path_port_url": "/api/login",
            "vuln_parameter": "username",
            "description": "The application appears vulnerable based on the supplied evidence.",
            "recommendations": "1. Use parameterized queries.",
            "cve_candidate": "CVE-2021-44228",
            "cwe_ids": ["CWE-89"],
            "cvss_vector_candidate": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
            "references_text": "",
            "additional_observations": "Evidence #1 shows the affected endpoint.",
        }
        self.assertEqual(result, expected)
        self.assertNotIn("cvss_score", result)
        self.assertNotIn("random_field", result)
