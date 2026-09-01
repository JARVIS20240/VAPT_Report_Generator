"""AI services package exposing provider abstraction and resolution helper."""
from __future__ import annotations

import os
from typing import Optional

from .base import AIService, ChatMessage, ChatResponse
from .fallback import FallbackAIService
from .gemini import GeminiAIService
from .groq import GroqAIService
from .huggingface import HuggingFaceAIService

__all__ = [
    "AIService",
    "ChatMessage",
    "ChatResponse",
    "HuggingFaceAIService",
    "GeminiAIService",
    "GroqAIService",
    "FallbackAIService",
    "get_ai_service",
]


def get_ai_service(provider: Optional[str] = None) -> AIService:
    """Resolves and returns the configured AIService implementation.

    - "gemini" -> GeminiAIService
    - "groq" -> GroqAIService
    - "huggingface" -> HuggingFaceAIService
    - "fallback" / None -> FallbackAIService (Hugging Face -> Gemini -> Groq)
    """
    chosen = (provider or os.environ.get("AI_PROVIDER", "fallback")).lower()

    if chosen == "gemini":
        return GeminiAIService()
    elif chosen == "groq":
        return GroqAIService()
    elif chosen == "huggingface":
        return HuggingFaceAIService()
    elif chosen in ("fallback", "auto", "multi"):
        return FallbackAIService()

    return FallbackAIService()
