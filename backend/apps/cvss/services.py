"""Thin wrapper around the `cvss` PyPI lib so callers don't import it directly.

The lib is the single source of truth on the server. Frontend `cvssV31.ts`
mirrors the same FIRST.org formulas; both must be kept in sync if the spec
ever changes. Returns plain dicts so DRF can serialize without help.
"""
from __future__ import annotations

from decimal import Decimal

from cvss import CVSS3
from cvss.exceptions import CVSS3Error


class CvssVectorError(ValueError):
    """Raised when a vector string is malformed or fails CVSS v3.1 validation."""


def _bucket(score: Decimal) -> str:
    """CVSS v3.1 numeric → severity bucket. Must match Phase 3 derive_severity."""
    s = float(score)
    if s == 0.0:
        return "info"
    if s < 4.0:
        return "low"
    if s < 7.0:
        return "medium"
    if s < 9.0:
        return "high"
    return "critical"


def score(vector: str) -> dict:
    """Parse a CVSS v3.1 vector and return computed scores + severity buckets.

    Output mirrors what the frontend calculator displays — base/temporal/
    environmental as Decimal-quantized floats (1 dp) plus a severity string
    derived from the highest of the three (matches Phase 3 rule).
    """
    if not vector or not vector.strip():
        raise CvssVectorError("vector is required")
    try:
        c = CVSS3(vector.strip())
    except CVSS3Error as exc:
        raise CvssVectorError(str(exc)) from exc

    base = c.base_score
    temporal = c.temporal_score
    environmental = c.environmental_score
    return {
        "vector": c.clean_vector(),
        "base": base,
        "temporal": temporal,
        "environmental": environmental,
        "severity": _bucket(environmental),
        "severity_base": _bucket(base),
        "severity_temporal": _bucket(temporal),
        "severity_environmental": _bucket(environmental),
    }


def parse(vector: str) -> dict:
    """Parse a vector into a metric→value mapping (e.g. {'AV': 'N', 'AC': 'L', ...}).

    Returns only the metrics that were *literally* in the input — unlike the
    `cvss` lib's `.metrics` dict, which auto-fills modified-base metrics with
    their base equivalents. The paste-vector UX wants Temporal/Environmental
    sections to read "Not Defined" when the user pasted a base-only vector,
    so we keep absent metrics absent.
    """
    if not vector or not vector.strip():
        raise CvssVectorError("vector is required")
    cleaned = vector.strip()
    # Validate against the lib first — re-raises malformed input.
    try:
        c = CVSS3(cleaned)
    except CVSS3Error as exc:
        raise CvssVectorError(str(exc)) from exc

    body = c.clean_vector().split("/", 1)[1]  # drop "CVSS:3.1"
    metrics: dict[str, str] = {}
    for part in body.split("/"):
        if ":" not in part:
            continue
        k, v = part.split(":", 1)
        metrics[k] = v
    return {
        "vector": c.clean_vector(),
        "metrics": metrics,
    }
