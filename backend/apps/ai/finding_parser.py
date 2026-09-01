"""JSON parsing and schema normalization for AI-generated finding drafts (Phase 9.5, Piece 9.5.5).

IMPORTANT ARCHITECTURAL BOUNDARY:
This module validates ONLY the syntactic structure and data types of LLM output.
It does NOT validate security truth or authoritative status:
- `cve_candidate` remains an untrusted candidate string (validated in later phases via NVD service).
- `cvss_vector_candidate` remains an untrusted candidate string (scored in later phases via CVSS service).
- LLM-suggested numeric scores (e.g. `cvss_score`) or unknown fields are strictly discarded.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

__all__ = [
    "FindingParseError",
    "FindingJSONDecodeError",
    "FindingSchemaError",
    "parse_generate_finding_response",
]

EXPECTED_STRING_FIELDS = (
    "name",
    "vuln_path_port_url",
    "vuln_parameter",
    "description",
    "recommendations",
    "cve_candidate",
    "cvss_vector_candidate",
    "references_text",
    "additional_observations",
)

class FindingParseError(ValueError):
    """Base exception for generate_finding response parsing failures."""


class FindingJSONDecodeError(FindingParseError):
    """Raised when the raw LLM response cannot be decoded as JSON."""


class FindingSchemaError(FindingParseError):
    """Raised when the decoded JSON fails schema or type validation."""


# Fields where the model may return a list of strings instead of a single string.
# We coerce list[str] → "\n".join(...) rather than failing on model drift.
_LIST_COERCIBLE_STRING_FIELDS = frozenset((
    "recommendations",
    "description",
    "references_text",
    "additional_observations",
))


def _coerce_string_field(field: str, val: Any) -> str:
    """Coerces a field value to str, joining list-of-strings with newlines.

    Raises FindingSchemaError for any other non-string type.
    """
    if isinstance(val, str):
        return val.strip()
    if isinstance(val, list) and field in _LIST_COERCIBLE_STRING_FIELDS:
        # Accept a list only when every element is a string; join to a single string.
        if all(isinstance(item, str) for item in val):
            return "\n".join(item.strip() for item in val if item.strip())
        raise FindingSchemaError(
            f"Field '{field}' is a list but contains non-string elements."
        )
    raise FindingSchemaError(
        f"Field '{field}' must be a string, got {type(val).__name__}"
    )

def _strip_markdown_fences(text: str) -> str:
    """Strips optional Markdown code fences (e.g. ```json ... ```) enclosing JSON content."""
    trimmed = text.strip()
    if trimmed.startswith("```"):
        lines = trimmed.splitlines()
        # Remove opening fence line (```json, ```JSON, ```, etc.)
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        # Remove closing fence line
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        trimmed = "\n".join(lines).strip()
    return trimmed


def parse_generate_finding_response(response_text: str) -> Dict[str, Any]:
    """Parses and normalizes a raw LLM response string into a structured AI finding candidate.

    Args:
        response_text: Raw string response from AI provider.

    Returns:
        Normalized dictionary matching the 10 standard schema fields:
        {
            "name": str,
            "vuln_path_port_url": str,
            "vuln_parameter": str,
            "description": str,
            "recommendations": str,
            "cve_candidate": str,
            "cwe_ids": list[str],
            "cvss_vector_candidate": str,
            "references_text": str,
            "additional_observations": str,
        }

    Raises:
        FindingParseError: If input is not a string or is empty.
        FindingJSONDecodeError: If JSON decoding fails.
        FindingSchemaError: If JSON structure is not an object or contains invalid types.
    """
    if not isinstance(response_text, str):
        raise FindingParseError(
            f"Expected response_text to be a string, got {type(response_text).__name__}"
        )

    cleaned_text = _strip_markdown_fences(response_text)
    if not cleaned_text:
        raise FindingParseError("Response text is empty.")

    try:
        data = json.loads(cleaned_text)
    except json.JSONDecodeError as exc:
        logger.warning("Failed to decode JSON from AI generate_finding response.")
        raise FindingJSONDecodeError(
            f"Failed to decode JSON from AI response: {exc}"
        ) from exc

    if not isinstance(data, dict) or data is None:
        raise FindingSchemaError(
            f"Top-level JSON response must be an object/dict, got {type(data).__name__}"
        )

    # Type validation for string fields (coerces list-of-strings for designated fields)
    for field in EXPECTED_STRING_FIELDS:
        if field in data:
            val = data[field]
            if val is not None and not isinstance(val, str):
                # _coerce_string_field raises FindingSchemaError for invalid types
                _coerce_string_field(field, val)

    # Type validation for cwe_ids list
    if "cwe_ids" in data:
        cwe_val = data["cwe_ids"]
        if cwe_val is not None and not isinstance(cwe_val, list):
            raise FindingSchemaError(
                f"Field 'cwe_ids' must be a list of strings, got {type(cwe_val).__name__}"
            )
        if isinstance(cwe_val, list):
            for idx, item in enumerate(cwe_val):
                if not isinstance(item, str):
                    raise FindingSchemaError(
                        f"Item at index {idx} in 'cwe_ids' must be a string, got {type(item).__name__}"
                    )

    # Construct normalized candidate dictionary with exact schema and safe defaults
    raw_cwe = data.get("cwe_ids")
    normalized_cwe: List[str] = (
        [item.strip() for item in raw_cwe if isinstance(item, str)]
        if isinstance(raw_cwe, list)
        else []
    )

    def _norm(field: str) -> str:
        """Normalise a single string field, coercing list-of-strings when appropriate."""
        val = data.get(field)
        if val is None:
            return ""
        if isinstance(val, str):
            return val.strip()
        # list coercion (already validated above; safe to call again)
        if isinstance(val, list) and field in _LIST_COERCIBLE_STRING_FIELDS:
            return "\n".join(item.strip() for item in val if isinstance(item, str) and item.strip())
        return ""

    normalized: Dict[str, Any] = {
        "name": _norm("name"),
        "vuln_path_port_url": _norm("vuln_path_port_url"),
        "vuln_parameter": _norm("vuln_parameter"),
        "description": _norm("description"),
        "recommendations": _norm("recommendations"),
        "cve_candidate": _norm("cve_candidate"),
        "cwe_ids": normalized_cwe,
        "cvss_vector_candidate": _norm("cvss_vector_candidate"),
        "references_text": _norm("references_text"),
        "additional_observations": _norm("additional_observations"),
    }

    return normalized
