"""Versioned AI prompt template loader and rendering engine."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

import jinja2

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"

# Explicit supported features and allowed versions
SUPPORTED_PROMPTS: Dict[str, List[str]] = {
    "recommendations": ["v1", "v2", "v3"],
    "polish_description": ["v1", "v2", "v3"],
    "executive_summary": ["v1"],
    "suggest_title": ["v1"],
    "generate_finding": ["v1"],
    "caption": ["v1"],
}


def _validate_feature_and_version(feature: str, version: str) -> Path:
    """Validates feature & version against whitelist and returns template Path."""
    if feature not in SUPPORTED_PROMPTS:
        raise ValueError(
            f"Unsupported AI feature '{feature}'. Supported features: {list(SUPPORTED_PROMPTS.keys())}"
        )

    allowed_versions = SUPPORTED_PROMPTS[feature]
    if version not in allowed_versions:
        raise ValueError(
            f"Unsupported version '{version}' for feature '{feature}'. Supported versions: {allowed_versions}"
        )

    template_path = PROMPTS_DIR / f"{feature}.{version}.md"
    if not template_path.is_file():
        raise FileNotFoundError(f"Prompt template file not found at: {template_path}")

    return template_path


def load_prompt(feature: str, version: str = "v1") -> str:
    """Loads raw Markdown prompt template string from disk.

    Args:
        feature: The AI feature name ("recommendations", "polish_description", "executive_summary", "suggest_title", "generate_finding", "caption").
        version: Explicit version identifier (defaults to "v1").

    Returns:
        Raw template contents as a string.

    Raises:
        ValueError: If feature or version is unsupported.
        FileNotFoundError: If template file does not exist on disk.
    """
    template_path = _validate_feature_and_version(feature, version)
    with open(template_path, "r", encoding="utf-8") as f:
        return f.read()


def _validate_context(feature: str, context: Dict[str, Any]) -> None:
    """Validates presence of required fields for the specific feature."""
    if not isinstance(context, dict):
        raise ValueError(f"Context must be a dictionary, got {type(context).__name__}")

    if feature == "recommendations":
        finding = context.get("finding")
        if not isinstance(finding, dict):
            raise ValueError("Feature 'recommendations' requires 'finding' dictionary in context.")
        if not finding.get("title"):
            raise ValueError("Feature 'recommendations' requires 'finding.title'.")
        if not finding.get("description"):
            raise ValueError("Feature 'recommendations' requires 'finding.description'.")

    elif feature == "polish_description":
        raw_text = context.get("raw_text")
        if not raw_text or not isinstance(raw_text, str) or not raw_text.strip():
            raise ValueError("Feature 'polish_description' requires non-empty 'raw_text' in context.")
        finding = context.get("finding")
        if not isinstance(finding, dict) or not finding.get("title"):
            raise ValueError("Feature 'polish_description' requires 'finding' dictionary with 'title'.")

    elif feature == "suggest_title":
        finding = context.get("finding")
        if not isinstance(finding, dict):
            raise ValueError("Feature 'suggest_title' requires 'finding' dictionary in context.")

    elif feature == "executive_summary":
        report = context.get("report")
        if not isinstance(report, dict):
            raise ValueError("Feature 'executive_summary' requires 'report' dictionary in context.")
        if not report.get("title"):
            raise ValueError("Feature 'executive_summary' requires 'report.title'.")
        findings = report.get("findings")
        if findings is None or not isinstance(findings, list):
            raise ValueError("Feature 'executive_summary' requires a 'report.findings' list.")

    elif feature == "generate_finding":
        ocr_data = context.get("ocr_data")
        if ocr_data is not None and not isinstance(ocr_data, (list, tuple)):
            raise ValueError("Feature 'generate_finding' context field 'ocr_data' must be a list if provided.")
        analyst_notes = context.get("analyst_notes")
        if analyst_notes is not None and not isinstance(analyst_notes, str):
            raise ValueError("Feature 'generate_finding' context field 'analyst_notes' must be a string if provided.")
        project_scope = context.get("project_scope")
        if project_scope is not None and not isinstance(project_scope, str):
            raise ValueError("Feature 'generate_finding' context field 'project_scope' must be a string if provided.")

    elif feature == "caption":
        context_field = context.get("context")
        if context_field is not None and not isinstance(context_field, str):
            raise ValueError("Feature 'caption' context field 'context' must be a string if provided.")
        ocr_field = context.get("ocr_text")
        if ocr_field is not None and not isinstance(ocr_field, str):
            raise ValueError("Feature 'caption' context field 'ocr_text' must be a string if provided.")


def render_prompt(
    feature: str,
    version: str = "v1",
    context: Optional[Dict[str, Any]] = None,
) -> str:
    """Loads and renders a versioned prompt template with structured finding/report context.

    Args:
        feature: The AI feature name.
        version: Explicit version identifier (e.g. "v1").
        context: Dictionary containing structured data (finding, report, raw_text).

    Returns:
        Rendered prompt string ready for sending to an AI provider.

    Raises:
        ValueError: If feature, version, or required context fields are missing or invalid.
    """
    ctx = context or {}
    _validate_context(feature, ctx)
    raw_template = load_prompt(feature, version)

    # Safe Jinja2 rendering (no exec/eval)
    env = jinja2.Environment(
        autoescape=False,
        trim_blocks=True,
        lstrip_blocks=True,
        undefined=jinja2.Undefined,
    )
    template = env.from_string(raw_template)
    rendered = template.render(**ctx)

    return rendered
