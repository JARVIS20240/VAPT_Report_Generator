"""Evidence screenshot caption generation engine and strict quality validation (Phase 9.5, Piece 9.5.12)."""
from __future__ import annotations

import base64
import logging
import os
import re
from typing import Any, Dict, Optional, Tuple

from .ocr import extract_text_from_screenshot
from .prompt_loader import render_prompt
from .redaction import redact_sensitive_data
from .services import get_ai_service
from .services.base import AIService, ChatResponse

logger = logging.getLogger(__name__)

MAX_CAPTION_LENGTH = 300


class CaptionValidationError(ValueError):
    """Raised when generated AI caption fails quality, length, or formatting constraints."""


def _strip_markdown_fences_and_quotes(text: str) -> str:
    """Strips optional Markdown code fences, backticks, and surrounding quotes."""
    trimmed = text.strip()
    if trimmed.startswith("```"):
        lines = trimmed.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        trimmed = "\n".join(lines).strip()

    # Strip single surrounding matching quotes if the whole response is quoted
    if (trimmed.startswith('"') and trimmed.endswith('"') and len(trimmed) >= 2) or (
        trimmed.startswith("'") and trimmed.endswith("'") and len(trimmed) >= 2
    ):
        trimmed = trimmed[1:-1].strip()

    return trimmed


def validate_and_clean_caption(raw_text: str) -> str:
    """Validates and normalizes caption text without blind sentence slicing.

    Constraints:
    - Must be a non-empty string
    - Must not contain Markdown headings (#, ##)
    - Must not contain bullet/numbered list items
    - Must not contain multiple paragraphs
    - Must not exceed MAX_CAPTION_LENGTH (300 characters)

    Raises:
        CaptionValidationError: If the caption fails any constraint.
    """
    if not isinstance(raw_text, str):
        raise CaptionValidationError(
            f"Expected caption to be a string, got {type(raw_text).__name__}"
        )

    cleaned = _strip_markdown_fences_and_quotes(raw_text)
    if not cleaned:
        raise CaptionValidationError("Generated caption is empty.")

    # Reject Markdown headings
    for line in cleaned.splitlines():
        line_s = line.strip()
        if re.match(r"^#{1,6}\s+", line_s):
            raise CaptionValidationError("Generated caption contains Markdown headings.")

    # Reject bullet or numbered lists
    for line in cleaned.splitlines():
        line_s = line.strip()
        if re.match(r"^([-*•]|\d+[.)])\s+", line_s):
            raise CaptionValidationError("Generated caption contains list items.")

    # Reject multiple non-empty paragraphs
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", cleaned) if p.strip()]
    if len(paragraphs) > 1:
        raise CaptionValidationError("Generated caption contains multiple paragraphs.")

    # Collapse any internal newlines into single spaces for clean inline display
    single_line = " ".join(cleaned.split())

    # Strict length boundary (no blind slicing)
    if len(single_line) > MAX_CAPTION_LENGTH:
        raise CaptionValidationError(
            f"Generated caption exceeds maximum length of {MAX_CAPTION_LENGTH} characters "
            f"(got {len(single_line)})."
        )

    return single_line


def generate_image_caption(
    image_bytes: bytes,
    mime_type: str = "image/png",
    *,
    context: Optional[str] = None,
    service: Optional[AIService] = None,
    model: Optional[str] = None,
) -> Tuple[str, ChatResponse]:
    """Generates an evidence-grounded caption for an image using OCR evidence and AI service.

    Args:
        image_bytes: Raw bytes of the screenshot image.
        mime_type: MIME type string (e.g. "image/png", "image/jpeg").
        context: Optional trusted context (e.g. finding title or analyst note).
        service: Optional AIService instance (defaults to get_ai_service()).
        model: Optional vision model override.

    Returns:
        Tuple of (clean_caption_string, raw_ChatResponse).

    Raises:
        ValueError: If image_bytes is empty or invalid.
        CaptionValidationError: If the model response violates caption constraints.
        RuntimeError / TimeoutError / PermissionError: If AI provider fails.
    """
    if not image_bytes or not isinstance(image_bytes, (bytes, bytearray)):
        raise ValueError("image_bytes must be non-empty bytes.")

    ai_service = service or get_ai_service()

    # 1. Extract OCR text evidence locally from screenshot image
    ocr_text = ""
    try:
        ocr_text = extract_text_from_screenshot(image_bytes)
    except Exception as exc:
        logger.debug("OCR extraction failed during captioning: %s", exc)

    # 2. Redact sensitive context and OCR data
    redacted_context = redact_sensitive_data(context) if context else ""
    redacted_ocr = redact_sensitive_data(ocr_text) if ocr_text else ""

    prompt_context: Dict[str, Any] = {}
    if redacted_context:
        prompt_context["context"] = redacted_context
    if redacted_ocr:
        prompt_context["ocr_text"] = redacted_ocr

    rendered_prompt = render_prompt("caption", version="v1", context=prompt_context)

    target_model = (
        model
        or os.environ.get("AI_VISION_MODEL")
        or getattr(ai_service, "default_model", None)
    )

    # 3. If a distinct vision model is explicitly configured, attempt multimodal payload first
    is_explicit_vision_model = bool(os.environ.get("AI_VISION_MODEL"))
    chat_response = None

    if is_explicit_vision_model:
        b64_image = base64.b64encode(image_bytes).decode("ascii")
        image_data_uri = f"data:{mime_type};base64,{b64_image}"
        multimodal_messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": rendered_prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": image_data_uri},
                    },
                ],
            }
        ]
        try:
            chat_response = ai_service.chat(
                multimodal_messages,
                model=target_model,
                temperature=0.2,
                max_tokens=250,
            )
        except Exception as exc:
            logger.warning("Vision model call failed, falling back to text-only with OCR: %s", exc)

    # 4. Standard text-based chat completions with extracted OCR evidence
    if chat_response is None:
        text_messages = [
            {
                "role": "user",
                "content": rendered_prompt,
            }
        ]
        chat_response = ai_service.chat(
            text_messages,
            model=target_model,
            temperature=0.2,
            max_tokens=250,
        )

    clean_caption = validate_and_clean_caption(chat_response.content)
    return clean_caption, chat_response
