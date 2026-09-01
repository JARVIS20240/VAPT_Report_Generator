"""Unit tests for versioned AI prompt loading and rendering (Phase 9, Piece 9.4)."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from apps.ai.prompt_loader import load_prompt, render_prompt, SUPPORTED_PROMPTS


class TestPromptLoader:
    """Test suite for prompt_loader module."""

    def test_load_recommendations_v1(self):
        """Load recommendations/v1 template and verify structure and content."""
        template = load_prompt("recommendations", "v1")
        assert isinstance(template, str)
        assert len(template) > 50
        assert "# ROLE" in template
        assert "# TASK" in template
        assert "finding.title" in template
        assert "remediation" in template.lower()

    def test_load_polish_description_v1(self):
        """Load polish_description/v1 template and verify structure and content."""
        template = load_prompt("polish_description", "v1")
        assert isinstance(template, str)
        assert len(template) > 50
        assert "# ROLE" in template
        assert "raw_text" in template
        assert "analyst" in template.lower()

    def test_load_executive_summary_v1(self):
        """Load executive_summary/v1 template and verify structure and content."""
        template = load_prompt("executive_summary", "v1")
        assert isinstance(template, str)
        assert len(template) > 50
        assert "# ROLE" in template
        assert "report.findings" in template
        assert "Executive Overview" in template

    def test_render_recommendations_with_real_finding_data(self):
        """Render recommendations.v1 with realistic finding data and verify output."""
        context = {
            "finding": {
                "title": "SQL Injection in User Search",
                "description": "The user search endpoint concatenates untrusted input into a SQL query.",
                "cve": "CVE-2026-12345",
                "cwe": "CWE-89",
                "cvss": 9.8,
                "severity": "Critical",
                "vuln_path_port_url": "https://target.example.com/api/users",
                "vuln_parameter": "query",
                "recommendations": "Use parameterized queries.",
            }
        }
        rendered = render_prompt("recommendations", "v1", context)

        assert "SQL Injection in User Search" in rendered
        assert "The user search endpoint concatenates untrusted input" in rendered
        assert "CVE-2026-12345" in rendered
        assert "CWE-89" in rendered
        assert "9.8" in rendered
        assert "Critical" in rendered
        assert "https://target.example.com/api/users" in rendered
        assert "query" in rendered
        assert "{{" not in rendered
        assert "}}" not in rendered

    def test_load_recommendations_v2(self):
        """Load recommendations/v2 template and verify structure and content."""
        template = load_prompt("recommendations", "v2")
        assert isinstance(template, str)
        assert len(template) > 50
        assert "# ROLE" in template
        assert "# TASK" in template
        assert "SHORT, NUMBERED list" in template
        assert "Do NOT include a title" in template

    def test_load_polish_description_v2(self):
        """Load polish_description/v2 template and verify structure and content."""
        template = load_prompt("polish_description", "v2")
        assert isinstance(template, str)
        assert len(template) > 50
        assert "# ROLE" in template
        assert "SINGLE block of plain prose" in template
        assert "roughly the same length" in template

    def test_render_recommendations_v2_with_real_finding_data(self):
        """Render recommendations.v2 with realistic finding data."""
        context = {
            "finding": {
                "title": "Apache Log4j Remote Code Execution",
                "description": "Log4j JNDI lookup vulnerability allows RCE.",
                "cve": "CVE-2021-44228",
                "cwe": "CWE-502",
                "cvss": 10.0,
                "severity": "Critical",
                "vuln_path_port_url": "https://target.example.com/api",
                "vuln_parameter": "X-Api-Version",
                "recommendations": "Upgrade Log4j.",
            }
        }
        rendered = render_prompt("recommendations", "v2", context)
        assert "Apache Log4j Remote Code Execution" in rendered
        assert "CVE-2021-44228" in rendered
        assert "CWE-502" in rendered
        assert "10.0" in rendered
        assert "SHORT, NUMBERED list" in rendered
        assert "{{" not in rendered
        assert "}}" not in rendered

    def test_load_recommendations_v3(self):
        """Load recommendations/v3 template and verify structure and content."""
        template = load_prompt("recommendations", "v3")
        assert isinstance(template, str)
        assert len(template) > 50
        assert "# ROLE" in template
        assert "# TASK" in template
        assert "3-5 numbered remediation action items" in template
        assert "approximately 40 words or fewer" in template
        assert "Do not invent or assume product versions" in template

    def test_load_polish_description_v3(self):
        """Load polish_description/v3 template and verify structure and content."""
        template = load_prompt("polish_description", "v3")
        assert isinstance(template, str)
        assert len(template) > 50
        assert "# ROLE" in template
        assert "authoritative factual basis" in template
        assert "target 3-5 sentences" in template
        assert "one cohesive paragraph of plain prose only" in template

    def test_render_recommendations_v3_with_real_finding_data(self):
        """Render recommendations.v3 with realistic finding data and verify contract."""
        context = {
            "finding": {
                "title": "Remote Code Execution (RCE)",
                "description": "Apache Log4j2 2.0-beta9 through 2.15.0 excluding security releases is affected by JNDI RCE.",
                "cve": "CVE-2021-44228",
                "cwe": "CWE-502",
                "cvss": 10.0,
                "severity": "Critical",
                "vuln_path_port_url": "/jenkins/script",
                "vuln_parameter": "Script",
                "additional_observations": "Successfully executed system commands through exposed endpoint.",
                "recommendations": "Disable public access to Script Console, upgrade Jenkins.",
            }
        }
        rendered = render_prompt("recommendations", "v3", context)
        assert "Remote Code Execution (RCE)" in rendered
        assert "CVE-2021-44228" in rendered
        assert "CWE-502" in rendered
        assert "10.0" in rendered
        assert "/jenkins/script" in rendered
        assert "3-5 numbered remediation action items" in rendered
        assert "40 words or fewer" in rendered
        assert "Reference Material Only" in rendered
        assert "{{" not in rendered
        assert "}}" not in rendered

    def test_render_polish_description_v3_with_real_finding_data(self):
        """Render polish_description.v3 with raw notes and verify contract."""
        context = {
            "finding": {
                "title": "Remote Code Execution (RCE)",
                "vuln_path_port_url": "/jenkins/script",
                "vuln_parameter": "Script",
                "cve": "CVE-2021-44228",
                "cwe": "CWE-502",
                "cvss": 10.0,
            },
            "raw_text": "we found log4j jndi injection header in user-agent header. it connects back to ldap server.",
        }
        rendered = render_prompt("polish_description", "v3", context)
        assert "we found log4j jndi injection" in rendered
        assert "Remote Code Execution (RCE)" in rendered
        assert "authoritative factual basis" in rendered
        assert "target 3-5 sentences" in rendered
        assert "one cohesive paragraph of plain prose only" in rendered
        assert "{{" not in rendered
        assert "}}" not in rendered

    def test_render_executive_summary_with_multiple_findings(self):
        """Render executive_summary.v1 with multiple findings and length contract."""
        context = {
            "report": {
                "title": "Web Application Security Assessment",
                "company_name": "Example Corp",
                "project_name": "External VAPT",
                "scope": "https://app.example.com and APIs",
                "findings": [
                    {
                        "title": "SQL Injection in User Search",
                        "severity": "Critical",
                        "cvss": 9.8,
                        "cve": "CVE-2026-12345",
                        "cwe": "CWE-89",
                        "description": "SQLi in login/search.",
                    },
                    {
                        "title": "Broken Access Control",
                        "severity": "High",
                        "cvss": 8.5,
                        "cve": None,
                        "cwe": "CWE-284",
                        "description": "IDOR allowing unauthorized user profile view.",
                    },
                    {
                        "title": "Missing Security Headers",
                        "severity": "Medium",
                        "cvss": 5.3,
                        "cve": None,
                        "cwe": "CWE-16",
                        "description": "Missing HSTS and CSP headers.",
                    },
                    {
                        "title": "Information Disclosure",
                        "severity": "Low",
                        "cvss": 3.1,
                        "cve": None,
                        "cwe": "CWE-200",
                        "description": "Server header banner exposes Apache version.",
                    },
                ],
                "executive_summary": "Draft summary notes by lead auditor.",
            }
        }
        rendered = render_prompt("executive_summary", "v1", context)

        assert "Web Application Security Assessment" in rendered
        assert "Example Corp" in rendered
        assert "External VAPT" in rendered
        assert "SQL Injection in User Search" in rendered
        assert "Broken Access Control" in rendered
        assert "Missing Security Headers" in rendered
        assert "Information Disclosure" in rendered
        assert "CRITICAL" in rendered
        assert "HIGH" in rendered
        assert "3-6 paragraphs" in rendered
        assert "below 700 words" in rendered
        assert "{{" not in rendered
        assert "}}" not in rendered

    def test_render_suggest_title_v1(self):
        """Render suggest_title.v1 and verify metadata constraints."""
        context = {
            "finding": {
                "title": "Draft SQL Injection",
                "description": "Login parameter is injectable.",
                "vuln_path_port_url": "/api/v1/auth",
                "vuln_parameter": "username",
                "cve": "CVE-2026-0001",
                "cwe": "CWE-89",
                "cvss": 9.8,
                "severity": "Critical",
            }
        }
        rendered = render_prompt("suggest_title", "v1", context)
        assert "Draft SQL Injection" in rendered
        assert "3 and 10 words" in rendered
        assert "Do NOT include the CVE ID, CVSS score" in rendered
        assert "{{" not in rendered
        assert "}}" not in rendered

    def test_optional_values_can_be_missing(self):
        """Render recommendations where optional CVE/CWE/CVSS fields are None or omitted."""
        context = {
            "finding": {
                "title": "Authentication Bypass",
                "description": "Allows bypassing login with empty password.",
                "cve": None,
                "cwe": None,
                "cvss": None,
                "severity": "Medium",
            }
        }
        rendered = render_prompt("recommendations", "v1", context)

        assert "Authentication Bypass" in rendered
        assert "Allows bypassing login with empty password." in rendered
        assert "N/A" in rendered
        assert "{{" not in rendered
        assert "}}" not in rendered

    def test_missing_required_data_raises_clear_error(self):
        """Validation errors are raised when required fields are missing."""
        # Recommendations missing description
        with pytest.raises(ValueError, match="finding.description"):
            render_prompt("recommendations", "v1", {"finding": {"title": "Test"}})

        # Polish description missing raw_text
        with pytest.raises(ValueError, match="raw_text"):
            render_prompt("polish_description", "v1", {"finding": {"title": "Test"}})

        # Executive summary missing report findings
        with pytest.raises(ValueError, match="findings"):
            render_prompt("executive_summary", "v1", {"report": {"title": "Report"}})

    def test_unknown_feature_rejected(self):
        """Calling with an unknown feature raises ValueError."""
        with pytest.raises(ValueError, match="Unsupported AI feature"):
            load_prompt("unknown_feature", "v1")

        with pytest.raises(ValueError, match="Unsupported AI feature"):
            render_prompt("invalid_feature", "v1", {})

    def test_unknown_version_rejected(self):
        """Calling with an unknown version raises ValueError."""
        with pytest.raises(ValueError, match="Unsupported version"):
            load_prompt("recommendations", "v999")

        with pytest.raises(ValueError, match="Unsupported version"):
            render_prompt("recommendations", "v999", {"finding": {"title": "A", "description": "B"}})

    def test_prompt_file_not_coupled_to_working_directory(self):
        """Prompt loader correctly locates templates regardless of current working directory."""
        cwd = os.getcwd()
        try:
            # Change to parent or root directory
            os.chdir(Path(cwd).parent)
            loaded = load_prompt("recommendations", "v1")
            assert len(loaded) > 0
            assert "# ROLE" in loaded
        finally:
            os.chdir(cwd)

    def test_load_generate_finding_v1(self):
        """TEST 1 & 2: Load generate_finding/v1 template and verify structure and role."""
        template = load_prompt("generate_finding", "v1")
        assert isinstance(template, str)
        assert len(template) > 50
        assert "# ROLE" in template
        assert "# TASK" in template
        # The section heading was updated in the hardened v1 prompt (Phase 9.5 fix)
        assert "ANTI-HALLUCINATION" in template
        assert "OUTPUT FORMAT" in template

    def test_render_generate_finding_with_analyst_notes(self):
        """TEST 3: Render generate_finding.v1 with analyst notes context."""
        context = {
            "analyst_notes": "Observed reflected payload in q parameter on staging environment.",
            "project_scope": "Web Application Assessment - Production API",
        }
        rendered = render_prompt("generate_finding", "v1", context)
        assert "Observed reflected payload in q parameter" in rendered
        assert "Web Application Assessment - Production API" in rendered
        assert "{{" not in rendered and "}}" not in rendered

    def test_render_generate_finding_with_ocr_evidence(self):
        """TEST 4: Render generate_finding.v1 with structured OCR evidence."""
        context = {
            "ocr_data": [
                {
                    "evidence_id": 1,
                    "image_index": 1,
                    "text": "POST /api/v1/auth/login HTTP/1.1\nHost: target.local",
                }
            ]
        }
        rendered = render_prompt("generate_finding", "v1", context)
        assert "Screenshot Evidence #1:" in rendered
        assert "POST /api/v1/auth/login HTTP/1.1" in rendered
        assert "{{" not in rendered and "}}" not in rendered

    def test_render_generate_finding_preserves_ocr_order(self):
        """TEST 5: Render generate_finding.v1 preserves the sequence of multiple screenshots."""
        context = {
            "ocr_data": [
                {"evidence_id": 1, "image_index": 1, "text": "STEP_ONE_REQUEST"},
                {"evidence_id": 2, "image_index": 2, "text": "STEP_TWO_PAYLOAD"},
                {"evidence_id": 3, "image_index": 3, "text": "STEP_THREE_RESPONSE"},
            ]
        }
        rendered = render_prompt("generate_finding", "v1", context)
        pos1 = rendered.find("STEP_ONE_REQUEST")
        pos2 = rendered.find("STEP_TWO_PAYLOAD")
        pos3 = rendered.find("STEP_THREE_RESPONSE")

        assert pos1 != -1 and pos2 != -1 and pos3 != -1
        assert pos1 < pos2 < pos3

    def test_render_generate_finding_empty_analyst_notes_and_ocr(self):
        """TEST 6 & 7: Render generate_finding.v1 with empty notes and empty OCR data."""
        rendered = render_prompt("generate_finding", "v1", {})
        assert "# ROLE" in rendered
        assert "# OUTPUT FORMAT" in rendered
        assert "{{" not in rendered and "}}" not in rendered

    def test_generate_finding_anti_hallucination_instructions(self):
        """TEST 8: generate_finding.v1 contains explicit anti-hallucination rules."""
        template = load_prompt("generate_finding", "v1")
        # Updated assertion: new prompt uses 'Ground ALL statements' (emphasis added in Phase 9.5 fix)
        assert "Ground" in template and "statements" in template
        assert "Do NOT extrapolate" in template
        assert "Do NOT invent product versions" in template
        # Phase 9.5 hardening: explicit CVE/CVSS/CWE evidence rules must be present
        assert "cve_candidate" in template
        assert "cvss_vector_candidate" in template

    def test_generate_finding_requests_expected_json_fields(self):
        """TEST 9: generate_finding.v1 schema specifies all 10 expected fields."""
        template = load_prompt("generate_finding", "v1")
        expected_fields = [
            '"name"',
            '"vuln_path_port_url"',
            '"vuln_parameter"',
            '"description"',
            '"recommendations"',
            '"cve_candidate"',
            '"cwe_ids"',
            '"cvss_vector_candidate"',
            '"references_text"',
            '"additional_observations"',
        ]
        for field in expected_fields:
            assert field in template

    def test_generate_finding_no_external_tools_instruction(self):
        """TEST 10: generate_finding.v1 explicitly forbids calling external tools or APIs."""
        template = load_prompt("generate_finding", "v1")
        assert "Do NOT call external tools" in template

    def test_generate_finding_context_validation(self):
        """Context validation enforces expected data types for generate_finding."""
        with pytest.raises(ValueError, match="must be a list"):
            render_prompt("generate_finding", "v1", {"ocr_data": "invalid_string_not_list"})

        with pytest.raises(ValueError, match="must be a string"):
            render_prompt("generate_finding", "v1", {"analyst_notes": 12345})

        with pytest.raises(ValueError, match="must be a string"):
            render_prompt("generate_finding", "v1", {"project_scope": ["invalid", "list"]})

    def test_no_unresolved_placeholders(self):
        """Render all features and ensure no raw Jinja2 placeholders remain."""
        recs = render_prompt(
            "recommendations",
            "v3",
            {"finding": {"title": "Test Finding", "description": "Test Desc"}},
        )
        assert "{{" not in recs and "}}" not in recs

        polish = render_prompt(
            "polish_description",
            "v3",
            {"finding": {"title": "Test Finding"}, "raw_text": "notes to polish"},
        )
        assert "{{" not in polish and "}}" not in polish

        exec_sum = render_prompt(
            "executive_summary",
            "v1",
            {"report": {"title": "Report", "findings": [{"title": "F1", "severity": "High"}]}},
        )
        assert "{{" not in exec_sum and "}}" not in exec_sum

        title = render_prompt(
            "suggest_title",
            "v1",
            {"finding": {"title": "Draft Title", "description": "Test Desc"}},
        )
        assert "{{" not in title and "}}" not in title

        gen_finding = render_prompt(
            "generate_finding",
            "v1",
            {"analyst_notes": "Sample note", "ocr_data": [{"image_index": 1, "text": "OCR"}]},
        )
        assert "{{" not in gen_finding and "}}" not in gen_finding

    def test_prompt_versions_are_explicit(self):
        """Feature + version mappings are strictly explicit without wildcard or silent fallback."""
        assert SUPPORTED_PROMPTS["recommendations"] == ["v1", "v2", "v3"]
        assert SUPPORTED_PROMPTS["polish_description"] == ["v1", "v2", "v3"]
        assert SUPPORTED_PROMPTS["executive_summary"] == ["v1"]
        assert SUPPORTED_PROMPTS["suggest_title"] == ["v1"]
        assert SUPPORTED_PROMPTS["generate_finding"] == ["v1"]

        # Default version is "v1"
        r1 = load_prompt("recommendations", "v1")
        r_default = load_prompt("recommendations")
        assert r1 == r_default

    def test_rendering_is_deterministic(self):
        """Identical inputs produce identical output."""
        context = {
            "finding": {
                "title": "Cross-Site Scripting (XSS)",
                "description": "Reflected XSS in search parameter.",
                "cve": "CVE-2026-9999",
                "cwe": "CWE-79",
                "cvss": 6.1,
                "severity": "Medium",
            }
        }
        res1 = render_prompt("recommendations", "v3", context)
        res2 = render_prompt("recommendations", "v3", context)
        assert res1 == res2

