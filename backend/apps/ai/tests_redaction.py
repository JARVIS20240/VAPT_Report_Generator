"""Unit tests for the pre-call redaction layer (Phase 9, Piece 9.3)."""
from __future__ import annotations

import pytest

from apps.ai.redaction import (
    TOKEN_EMAIL,
    TOKEN_HOSTNAME,
    TOKEN_IP,
    redact_sensitive_data,
)


class TestRedactionLayer:
    """Test suite for redact_sensitive_data."""

    def test_redacts_ipv4_address(self):
        """Input: 'Target: 192.168.1.20' -> 'Target: [REDACTED_IP]'."""
        text = "Target: 192.168.1.20"
        redacted = redact_sensitive_data(text)
        assert redacted == f"Target: {TOKEN_IP}"
        assert "192.168.1.20" not in redacted

    def test_redacts_multiple_ipv4_addresses(self):
        """Verify multiple IP addresses in the same text are all masked."""
        text = "Scanning targets 10.0.0.1 and 172.16.0.5, DNS at 8.8.8.8 and gateway 203.0.113.25."
        redacted = redact_sensitive_data(text)
        assert "10.0.0.1" not in redacted
        assert "172.16.0.5" not in redacted
        assert "8.8.8.8" not in redacted
        assert "203.0.113.25" not in redacted
        assert redacted.count(TOKEN_IP) == 4

    def test_rejects_invalid_ipv4_patterns(self):
        """Ensure non-IP numeric values like 999.999.999.999, 10.5, 1.2.3 are NOT masked as IPs."""
        text = "Values: 999.999.999.999, float 10.5, version 1.2.3, year 2025, int 123."
        redacted = redact_sensitive_data(text)
        assert TOKEN_IP not in redacted
        assert "999.999.999.999" in redacted
        assert "10.5" in redacted
        assert "1.2.3" in redacted

    def test_redacts_email_address(self):
        """Input: 'Contact security@example.com' -> 'Contact [REDACTED_EMAIL]'."""
        text = "Contact security@example.com"
        redacted = redact_sensitive_data(text)
        assert redacted == f"Contact {TOKEN_EMAIL}"
        assert "security@example.com" not in redacted

    def test_redacts_multiple_email_addresses(self):
        """Verify multiple email addresses are masked."""
        text = "Lead: admin@example.com, CC: security.team@example.org and analyst+vapt@example.co.in"
        redacted = redact_sensitive_data(text)
        assert "admin@example.com" not in redacted
        assert "security.team@example.org" not in redacted
        assert "analyst+vapt@example.co.in" not in redacted
        assert redacted.count(TOKEN_EMAIL) == 3

    def test_redacts_hostname(self):
        """Input: 'Server: app.example.com' -> 'Server: [REDACTED_HOSTNAME]'."""
        text = "Server: app.example.com"
        redacted = redact_sensitive_data(text)
        assert redacted == f"Server: {TOKEN_HOSTNAME}"
        assert "app.example.com" not in redacted

    def test_redacts_hostname_inside_url(self):
        """Input: 'https://app.example.com/login' -> 'https://[REDACTED_HOSTNAME]/login'."""
        text = "https://app.example.com/login"
        redacted = redact_sensitive_data(text)
        assert f"https://{TOKEN_HOSTNAME}/login" in redacted
        assert "app.example.com" not in redacted

    def test_redacts_ip_inside_url(self):
        """Input: 'https://192.168.1.10:443/login' -> 'https://[REDACTED_IP]:443/login'."""
        text = "https://192.168.1.10:443/login"
        redacted = redact_sensitive_data(text)
        assert f"https://{TOKEN_IP}:443/login" in redacted
        assert "192.168.1.10" not in redacted
        assert "443/login" in redacted

    def test_does_not_redact_cve_numbers(self):
        """Input: 'CVE-2026-12345 affects the service.' -> CVE identifier remains intact."""
        text = "CVE-2026-12345 affects the service."
        redacted = redact_sensitive_data(text)
        assert "CVE-2026-12345" in redacted

    def test_does_not_redact_normal_numeric_values(self):
        """Input: 'Port 443 returned HTTP 500 with CVSS 8.8.' -> unchanged."""
        text = "Port 443 returned HTTP 500 with CVSS 8.8."
        redacted = redact_sensitive_data(text)
        assert "Port 443" in redacted
        assert "HTTP 500" in redacted
        assert "CVSS 8.8" in redacted

    def test_realistic_vapt_fixture_redaction(self):
        """Verify realistic VAPT finding fixtures are sanitized."""
        fixture_a = (
            "The vulnerable application was identified at https://10.10.20.15/login. "
            "The affected host is web01.client.local. "
            "The analyst contact is security@client-example.com."
        )
        redacted = redact_sensitive_data(fixture_a)

        assert "10.10.20.15" not in redacted
        assert "web01.client.local" not in redacted
        assert "security@client-example.com" not in redacted
        assert TOKEN_IP in redacted
        assert TOKEN_HOSTNAME in redacted
        assert TOKEN_EMAIL in redacted
        assert "The vulnerable application was identified at" in redacted
        assert "The analyst contact is" in redacted

    def test_multiple_sensitive_types_in_single_finding(self):
        """Fixture with IP, hostname, and email in multiple locations."""
        fixture_b = (
            "The API endpoint https://api.acme-example.com:8443/v1/users exposes user data. "
            "Testing was performed from 192.168.50.25. Contact: pentest-team@acme-example.com."
        )
        redacted = redact_sensitive_data(fixture_b)

        assert "api.acme-example.com" not in redacted
        assert "192.168.50.25" not in redacted
        assert "pentest-team@acme-example.com" not in redacted
        assert f"https://{TOKEN_HOSTNAME}:8443/v1/users" in redacted
        assert TOKEN_IP in redacted
        assert TOKEN_EMAIL in redacted

    def test_edge_cases(self):
        """Punctuation, ports, parentheses, casing, and repeated occurrences."""
        edge_text = (
            "Target (see https://10.10.10.10:443/ and mailto:SECURITY@EXAMPLE.COM). "
            "Also check APP.CLIENT-EXAMPLE.COM:8080 or 10.10.10.10."
        )
        redacted = redact_sensitive_data(edge_text)

        assert "10.10.10.10" not in redacted
        assert "SECURITY@EXAMPLE.COM" not in redacted
        assert "APP.CLIENT-EXAMPLE.COM" not in redacted
        assert "app.client-example.com" not in redacted
        assert TOKEN_IP in redacted
        assert TOKEN_EMAIL in redacted
        assert TOKEN_HOSTNAME in redacted

    def test_no_false_positives(self):
        """Ordinary VAPT terminology remains unchanged and unredacted."""
        normal_text = (
            "The application returned HTTP 500. "
            "Port 443 was accessible. "
            "CVSS score was 8.8. "
            "The vulnerability was classified as CWE-89."
        )
        redacted = redact_sensitive_data(normal_text)
        assert redacted == normal_text

    def test_determinism(self):
        """Calling redact_sensitive_data multiple times on identical input yields identical output."""
        fixture = (
            "Infrastructure: 172.16.10.44:3389 hostname win-prod-01.corp-example.com "
            "contact soc@corp-example.com."
        )
        res1 = redact_sensitive_data(fixture)
        res2 = redact_sensitive_data(fixture)
        assert res1 == res2

    def test_non_string_input_raises_type_error(self):
        """Passing non-string objects (None, int, dict) raises TypeError."""
        with pytest.raises(TypeError):
            redact_sensitive_data(None)  # type: ignore

        with pytest.raises(TypeError):
            redact_sensitive_data(12345)  # type: ignore

        with pytest.raises(TypeError):
            redact_sensitive_data(["192.168.1.1"])  # type: ignore

    def test_empty_string(self):
        """Empty string returns empty string."""
        assert redact_sensitive_data("") == ""
