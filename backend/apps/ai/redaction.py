"""Pre-call redaction layer for masking client-sensitive network and identity data.

Masks:
1. Email addresses -> [REDACTED_EMAIL]
2. IPv4 addresses  -> [REDACTED_IP]
3. Hostnames/domains -> [REDACTED_HOSTNAME]
"""
from __future__ import annotations

import re

TOKEN_EMAIL = "[REDACTED_EMAIL]"
TOKEN_IP = "[REDACTED_IP]"
TOKEN_HOSTNAME = "[REDACTED_HOSTNAME]"

# 1. Email Regex: Matches standard email addresses
EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
    re.IGNORECASE,
)

# 2. IPv4 Regex: Matches strict 0-255 octets
OCTET = r"(?:25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9]?[0-9])"
IPV4_RE = re.compile(
    rf"(?<![0-9]\.)\b{OCTET}\.{OCTET}\.{OCTET}\.{OCTET}\b(?!\.[0-9])"
)

# 3. Hostname / Domain Regex:
# Matches domain names with at least one dot and standard TLD / internal suffixes (e.g. .local, .internal, .corp).
# Ignores existing redaction tokens and pure numeric strings.
HOSTNAME_RE = re.compile(
    r"\b(?!(?:REDACTED_IP|REDACTED_EMAIL|REDACTED_HOSTNAME)\b)"
    r"(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+"
    r"(?:[a-zA-Z]{2,}|local|internal|corp|lan|test)\b",
    re.IGNORECASE,
)


def redact_sensitive_data(text: str) -> str:
    """Masks IPv4 addresses, email addresses, and hostnames in the input text.

    Args:
        text: Input string (e.g. finding description or prompt).

    Returns:
        Redacted string with sensitive data replaced with standardized tokens.

    Raises:
        TypeError: If input text is not a string.
    """
    if not isinstance(text, str):
        raise TypeError(f"Expected str, got {type(text).__name__}")

    if not text:
        return ""

    # Step 1: Redact Emails first (so domain in email isn't matched separately as hostname)
    result = EMAIL_RE.sub(TOKEN_EMAIL, text)

    # Step 2: Redact IPv4 addresses (so IP isn't matched as hostname)
    result = IPV4_RE.sub(TOKEN_IP, result)

    # Step 3: Redact Hostnames and Domain names
    result = HOSTNAME_RE.sub(TOKEN_HOSTNAME, result)

    return result
