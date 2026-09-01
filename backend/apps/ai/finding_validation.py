"""Authoritative CVE candidate validation and CVSS calculation for AI finding drafts (Phase 9.5, Piece 9.5.6).

CRITICAL ARCHITECTURAL PRINCIPLES:
- The LLM is NOT authoritative for security facts.
- CVE candidates are validated via the existing NVD service (apps.enrichment.services_nvd).
- CVSS candidate vectors are scored via the authoritative CVSS service (apps.cvss.services).
- LLM-provided numeric scores, severity values, or unverified CVEs are strictly rejected.
- CVE and CVSS validations are executed independently.
- Validation failures degrade gracefully to safe empty defaults without throwing unhandled exceptions.

AUTHORITATIVE CVSS PRECEDENCE (Phase 9.5 Fix):
When NVD validates a CVE AND supplies an authoritative CVSS v3.1 vector, that authoritative
vector TAKES PRECEDENCE over any LLM-proposed vector. The flow is:

    LLM proposes CVE candidate + CVSS candidate
         ↓
    NVD validates CVE
         ↓
    Does NVD provide a CVSS v3.1 vector?
    ├── YES → authoritative NVD vector replaces LLM vector completely
    │         score is calculated from the authoritative vector by the CVSS engine
    └── NO  → LLM candidate vector is evaluated by the CVSS engine
              LLM-provided numeric scores are NEVER trusted (always discarded)

PROVENANCE TRACKING:
Adds deterministic provenance flags without modifying database schemas:
- cve_source: "explicit_evidence" | "nvd_validated" | "llm_candidate" | "unsupported"
- cwe_source: "nvd_authoritative" | "llm_candidate" | "none"
- cvss_source: "nvd_authoritative" | "ai_candidate" | "none"
"""
from __future__ import annotations

import logging
import re
from decimal import Decimal
from typing import Any, Dict, List, Optional

from rest_framework.exceptions import ValidationError

from apps.cvss.services import CvssVectorError, score as calculate_cvss_score
from apps.enrichment.services_nvd import (
    CVE_REGEX,
    CVENotFoundError,
    ServiceUnavailableError,
    get_cve_enrichment,
)

logger = logging.getLogger(__name__)

__all__ = [
    "validate_cve_candidate",
    "validate_cvss_candidate",
    "validate_finding_metadata",
]


def validate_cve_candidate(candidate: Optional[str]) -> Dict[str, Any]:
    """Validates an untrusted CVE candidate string using the authoritative NVD enrichment service.

    Args:
        candidate: Candidate CVE string from LLM (e.g. "CVE-2021-44228", "cve-2021-44228", "hello", "").

    Returns:
        Dictionary containing:
        {
            "cve_id": str,          # Canonical validated CVE ID (e.g. "CVE-2021-44228") or ""
            "cwes": list[str],      # Authoritative CWEs from NVD (or [])
            "description": str,     # NVD description (or "")
            "cvss_vector": str,     # NVD CVSS v3.1 vector (or "") — used for authoritative override
            "cvss_base": float|None,
            "severity": str,
            "is_valid": bool,
            "nvd_has_cvss": bool,   # True only when NVD returned a usable CVSS v3.1 vector
            "error": Optional[str],
        }
    """
    empty_result: Dict[str, Any] = {
        "cve_id": "",
        "cwes": [],
        "description": "",
        "cvss_vector": "",
        "cvss_base": None,
        "severity": "",
        "is_valid": False,
        "nvd_has_cvss": False,
        "error": None,
    }

    if not candidate or not isinstance(candidate, str):
        return empty_result

    cleaned = candidate.strip().upper()
    if not cleaned:
        return empty_result

    # Pre-check format with CVE_REGEX to avoid unnecessary service calls for garbage input
    if not CVE_REGEX.match(cleaned):
        logger.debug("Rejected malformed CVE candidate string: '%s'", candidate)
        return empty_result

    try:
        nvd_data = get_cve_enrichment(cleaned)
        nvd_cvss_vector = nvd_data.get("cvss_vector", "")
        nvd_has_cvss = bool(nvd_cvss_vector and nvd_cvss_vector.startswith("CVSS:3."))
        return {
            "cve_id": nvd_data.get("cve_id", cleaned),
            "cwes": nvd_data.get("cwes", []),
            "description": nvd_data.get("description", ""),
            "cvss_vector": nvd_cvss_vector,
            "cvss_base": nvd_data.get("cvss_base"),
            "severity": nvd_data.get("severity", ""),
            "is_valid": True,
            "nvd_has_cvss": nvd_has_cvss,
            "error": None,
            "nvd_data": nvd_data,
        }
    except CVENotFoundError as exc:
        logger.info("Candidate CVE '%s' not found in NVD: %s", cleaned, exc)
        return empty_result
    except (ValidationError, ServiceUnavailableError) as exc:
        logger.warning("NVD service validation/unavailability for CVE '%s': %s", cleaned, exc)
        res = dict(empty_result)
        res["error"] = str(exc)
        return res
    except Exception as exc:
        logger.warning("Unexpected error during NVD CVE enrichment for '%s': %s", cleaned, exc)
        res = dict(empty_result)
        res["error"] = str(exc)
        return res


def validate_cvss_candidate(candidate: Optional[str]) -> Dict[str, Any]:
    """Validates and scores an untrusted CVSS candidate vector using the authoritative CVSS service.

    Args:
        candidate: Candidate CVSS v3.1 vector string (e.g. "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H", "").

    Returns:
        Dictionary containing:
        {
            "cvss_vector": str,              # Cleaned canonical vector or ""
            "cvss_base": Decimal|None,       # Authoritative base score
            "cvss_temporal": Decimal|None,   # Authoritative temporal score
            "cvss_environmental": Decimal|None, # Authoritative environmental score
            "severity": str,                 # Authoritative severity bucket ("critical", "high", etc.) or ""
            "is_valid": bool,
            "error": Optional[str],
        }
    """
    empty_result: Dict[str, Any] = {
        "cvss_vector": "",
        "cvss_base": None,
        "cvss_temporal": None,
        "cvss_environmental": None,
        "severity": "",
        "is_valid": False,
        "error": None,
    }

    if not candidate or not isinstance(candidate, str):
        return empty_result

    cleaned = candidate.strip()
    if not cleaned:
        return empty_result

    try:
        score_data = calculate_cvss_score(cleaned)
        base = Decimal(str(score_data["base"])) if score_data.get("base") is not None else None
        temporal = Decimal(str(score_data["temporal"])) if score_data.get("temporal") is not None else None
        environmental = Decimal(str(score_data["environmental"])) if score_data.get("environmental") is not None else None
        return {
            "cvss_vector": score_data.get("vector", cleaned),
            "cvss_base": base,
            "cvss_temporal": temporal,
            "cvss_environmental": environmental,
            "severity": score_data.get("severity", ""),
            "is_valid": True,
            "error": None,
        }
    except (CvssVectorError, ValueError) as exc:
        logger.debug("Rejected invalid CVSS vector candidate '%s': %s", candidate, exc)
        res = dict(empty_result)
        res["error"] = str(exc)
        return res
    except Exception as exc:
        logger.warning("Unexpected error scoring CVSS vector candidate '%s': %s", candidate, exc)
        res = dict(empty_result)
        res["error"] = str(exc)
        return res


def validate_finding_metadata(
    draft: Dict[str, Any],
    evidence_text: Optional[str] = None,
) -> Dict[str, Any]:
    """Deterministically validates and enriches an AI finding candidate draft.

    Implements the authoritative CVSS precedence rule:
    When NVD validates a CVE and supplies a CVSS v3.1 vector, that vector replaces
    the LLM-proposed vector. Score and severity are always derived from the final
    accepted vector by the CVSS engine — never from LLM-supplied numeric values.

    Decision tree:
        NVD validates CVE + NVD has CVSS v3.1 vector?
            YES → final_vector = NVD authoritative vector → scored by CVSS engine
            NO  → final_vector = LLM candidate vector → scored by CVSS engine
                  (or empty if the LLM vector is also invalid)

    Args:
        draft: Normalized AI finding draft dictionary (from finding_parser.py).
        evidence_text: Optional raw/redacted evidence context used to check for explicit CVE mentions.

    Returns:
        Enriched dictionary containing all finding fields, authoritative CVE/CVSS metadata,
        and internal provenance descriptors (cve_source, cwe_source, cvss_source).
    """
    validated = dict(draft)

    # 1. Independent CVE Validation via NVD
    raw_cve = str(draft.get("cve_candidate") or "")
    cve_result = validate_cve_candidate(raw_cve)

    # Build evidence search corpus to verify explicit provenance
    evidence_corpus = ""
    if evidence_text and isinstance(evidence_text, str):
        evidence_corpus += evidence_text + " "
    if draft.get("evidence_text") and isinstance(draft.get("evidence_text"), str):
        evidence_corpus += str(draft.get("evidence_text")) + " "
    if draft.get("additional_observations") and isinstance(draft.get("additional_observations"), str):
        evidence_corpus += str(draft.get("additional_observations")) + " "

    if cve_result["is_valid"]:
        validated["cve_id"] = cve_result["cve_id"]
        # Check if the canonical CVE ID or raw string appears explicitly in the evidence corpus
        has_explicit = bool(
            evidence_corpus
            and re.search(r"\b" + re.escape(cve_result["cve_id"]) + r"\b", evidence_corpus, re.IGNORECASE)
        )
        cve_source = "explicit_evidence" if has_explicit else "nvd_validated"
    else:
        validated["cve_id"] = ""
        cve_source = "unsupported"

    validated["cve_source"] = cve_source

    # 2. Independent CWE Processing & Provenance
    if cve_result["is_valid"] and cve_result.get("cwes"):
        # Prefer authoritative CWE information from validated NVD data
        validated["cwe_ids"] = list(cve_result["cwes"])
        cwe_source = "nvd_authoritative"
    else:
        # Preserve existing candidate cwe_ids list
        raw_cwes = draft.get("cwe_ids")
        validated["cwe_ids"] = list(raw_cwes) if isinstance(raw_cwes, list) else []
        cwe_source = "llm_candidate" if validated["cwe_ids"] else "none"

    validated["cwe_source"] = cwe_source

    # 3. CVSS Authority Decision: NVD authoritative vector takes precedence when available.
    #
    # This implements the critical architectural fix:
    #   - LLM proposes a CVSS vector (e.g. 9.8 Critical for CVE-2016-2107)
    #   - NVD provides the authoritative vector for that CVE (e.g. 5.9 Medium)
    #   - The LLM's semantically incorrect vector MUST NOT survive
    #   - We always calculate the final score using the CVSS engine (never trust LLM's numeric score)
    #
    raw_cvss = str(draft.get("cvss_vector_candidate") or "")
    nvd_has_authoritative_cvss = cve_result["is_valid"] and cve_result.get("nvd_has_cvss", False)

    if nvd_has_authoritative_cvss:
        # Use the NVD-authoritative CVSS vector; discard the AI candidate entirely
        authoritative_vector = cve_result["cvss_vector"]
        logger.debug(
            "Using NVD-authoritative CVSS vector '%s' for CVE '%s' (AI candidate was '%s')",
            authoritative_vector,
            cve_result["cve_id"],
            raw_cvss,
        )
        cvss_result = validate_cvss_candidate(authoritative_vector)
        if not cvss_result["is_valid"]:
            # NVD vector exists but failed our parser (edge case: CVSS v2 only, malformed NVD data)
            # Fall back to LLM candidate as a last resort, clearly flagged
            logger.warning(
                "NVD-supplied CVSS vector '%s' failed CVSS engine validation for CVE '%s'. "
                "Falling back to AI candidate vector '%s'.",
                authoritative_vector,
                cve_result["cve_id"],
                raw_cvss,
            )
            cvss_result = validate_cvss_candidate(raw_cvss)
            cvss_source = "ai_candidate" if cvss_result["is_valid"] else "none"
        else:
            cvss_source = "nvd_authoritative"
    else:
        # No authoritative NVD CVSS available — evaluate LLM candidate vector
        cvss_result = validate_cvss_candidate(raw_cvss)
        cvss_source = "ai_candidate" if cvss_result["is_valid"] else "none"

    validated["cvss_vector"] = cvss_result["cvss_vector"]
    validated["cvss_base"] = cvss_result["cvss_base"]
    validated["cvss_temporal"] = cvss_result["cvss_temporal"]
    validated["cvss_environmental"] = cvss_result["cvss_environmental"]
    validated["severity"] = cvss_result["severity"]
    validated["cvss_source"] = cvss_source

    # 4. Preserve Core Finding Candidate Textual Fields
    validated["name"] = str(draft.get("name") or "")
    validated["vuln_path_port_url"] = str(draft.get("vuln_path_port_url") or "")
    validated["vuln_parameter"] = str(draft.get("vuln_parameter") or "")
    validated["description"] = str(draft.get("description") or "")
    validated["recommendations"] = str(draft.get("recommendations") or "")
    validated["references_text"] = str(draft.get("references_text") or "")
    validated["additional_observations"] = str(draft.get("additional_observations") or "")

    # Preserve candidates for inspection / diagnostics
    validated["cve_candidate"] = raw_cve
    validated["cvss_vector_candidate"] = raw_cvss

    # 5. Strictly Discard LLM Numeric Scores / Uncalculated / Internal Fields
    for ignored_key in ("cvss_score", "base_score", "temporal_score", "environmental_score", "evidence_text"):
        validated.pop(ignored_key, None)

    return validated
