"""Celery tasks and background helpers for AI generation (Phase 9)."""
from __future__ import annotations

from celery import shared_task

from .prompt_loader import render_prompt
from .redaction import redact_sensitive_data
from .services import get_ai_service


@shared_task(bind=True, max_retries=2, default_retry_delay=10)
def generate_ai_completion_task(
    self,
    feature: str,
    context: dict,
    version: str = "v1",
    model: str | None = None,
) -> dict:
    """Asynchronous Celery task for generating complete AI output in the background."""
    raw_prompt = render_prompt(feature, version=version, context=context)
    redacted_prompt = redact_sensitive_data(raw_prompt)

    service = get_ai_service()
    messages = [{"role": "user", "content": redacted_prompt}]

    try:
        response = service.chat(messages, model=model)
        return {
            "feature": feature,
            "version": version,
            "model": response.model,
            "content": response.content,
            "latency_ms": response.latency_ms,
            "tokens_in": response.tokens_in,
            "tokens_out": response.tokens_out,
        }
    except Exception as exc:
        raise self.retry(exc=exc)
