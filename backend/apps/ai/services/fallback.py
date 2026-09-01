"""Fallback AI service providing automatic failover between providers (e.g. HuggingFace -> Gemini -> Groq)."""
from __future__ import annotations

import logging
from typing import Any, Dict, Iterator, List, Optional

from .base import AIService, ChatResponse, MessageInput
from .gemini import GeminiAIService
from .groq import GroqAIService
from .huggingface import HuggingFaceAIService

logger = logging.getLogger(__name__)


class FallbackAIService(AIService):
    """Multi-provider AI service that tries a sequence of configured providers until one succeeds."""

    provider_name = "fallback"

    def __init__(
        self,
        providers: Optional[List[AIService]] = None,
        primary: Optional[AIService] = None,
        fallback: Optional[AIService] = None,
    ) -> None:
        self.providers: List[AIService] = []
        if providers:
            self.providers = [p for p in providers if p is not None]
        else:
            if primary is not None:
                self.providers.append(primary)
            if fallback is not None:
                self.providers.append(fallback)
            if not self.providers:
                self._init_default_providers()

        if not self.providers:
            raise ValueError(
                "No AI providers configured. Please set HF_TOKEN, GEMINI_API_KEY, or GROQ_API_KEY."
            )

        self.last_provider: Optional[str] = None
        self.last_model: Optional[str] = None

    @property
    def primary(self) -> Optional[AIService]:
        return self.providers[0] if self.providers else None

    @property
    def fallback(self) -> Optional[AIService]:
        return self.providers[1] if len(self.providers) > 1 else None

    def _init_default_providers(self) -> None:
        # 1. Primary: Hugging Face
        try:
            self.providers.append(HuggingFaceAIService())
        except Exception as exc:
            logger.debug("HuggingFace provider unavailable at init: %s", exc)

        # 2. Gemini fallback
        try:
            self.providers.append(GeminiAIService())
        except Exception as exc:
            logger.debug("Gemini provider unavailable at init: %s", exc)

        # 3. Groq fallback
        try:
            self.providers.append(GroqAIService())
        except Exception as exc:
            logger.debug("Groq provider unavailable at init: %s", exc)

    @property
    def default_model(self) -> str:
        for provider in self.providers:
            if hasattr(provider, "default_model"):
                return provider.default_model
        return "default"

    def chat(
        self,
        messages: List[MessageInput],
        *,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs: Any,
    ) -> ChatResponse:
        """Attempts chat completion across configured providers in sequence."""
        errors = []
        for i, provider in enumerate(self.providers):
            provider_name = getattr(provider, "provider_name", type(provider).__name__)
            try:
                # If model override matched the first provider's default, don't force it on fallback providers
                call_model = model
                if i > 0 and model and self.primary and model == getattr(self.primary, "default_model", None):
                    call_model = getattr(provider, "default_model", None)

                resp = provider.chat(
                    messages,
                    model=call_model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    **kwargs,
                )
                self.last_provider = getattr(resp, "provider", None) or provider_name
                self.last_model = resp.model
                return resp
            except Exception as exc:
                errors.append(f"{provider_name}: {exc}")
                logger.warning(
                    "AI provider (%s) failed (%s: %s). Trying next provider...",
                    provider_name,
                    type(exc).__name__,
                    exc,
                )

        error_summary = " | ".join(errors)
        raise RuntimeError(f"All AI providers failed. {error_summary}")

    def stream(
        self,
        messages: List[MessageInput],
        *,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs: Any,
    ) -> Iterator[str]:
        """Attempts streaming across configured providers in sequence."""
        errors = []
        for i, provider in enumerate(self.providers):
            provider_name = getattr(provider, "provider_name", type(provider).__name__)
            has_yielded = False
            try:
                call_model = model
                if i > 0 and model and self.primary and model == getattr(self.primary, "default_model", None):
                    call_model = getattr(provider, "default_model", None)

                stream_iter = provider.stream(
                    messages,
                    model=call_model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    **kwargs,
                )
                self.last_provider = provider_name
                self.last_model = getattr(provider, "default_model", "")
                for chunk in stream_iter:
                    has_yielded = True
                    yield chunk
                return
            except Exception as exc:
                if has_yielded:
                    raise exc
                errors.append(f"{provider_name}: {exc}")
                logger.warning(
                    "AI stream (%s) failed (%s: %s). Trying next provider...",
                    provider_name,
                    type(exc).__name__,
                    exc,
                )

        error_summary = " | ".join(errors)
        raise RuntimeError(f"All AI streaming providers failed. {error_summary}")

    def embed(
        self,
        texts: List[str],
        *,
        model: Optional[str] = None,
        **kwargs: Any,
    ) -> List[List[float]]:
        for provider in self.providers:
            try:
                return provider.embed(texts, model=model, **kwargs)
            except Exception:
                continue
        raise NotImplementedError("Embeddings are not implemented for configured AI providers.")
