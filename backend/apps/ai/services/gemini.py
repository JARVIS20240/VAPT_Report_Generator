"""Google Gemini OpenAI-compatible AI service implementation."""
from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, Iterator, List, Optional

import httpx

from .base import AIService, ChatMessage, ChatResponse, MessageInput

DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
DEFAULT_MODEL = "gemini-3.5-flash"


class GeminiAIService(AIService):
    """AI Service calling Google Gemini's OpenAI-compatible API endpoint."""

    provider_name = "gemini"

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        default_model: Optional[str] = None,
        timeout: float = 60.0,
    ) -> None:
        self.api_key = (
            api_key
            or os.environ.get("GEMINI_API_KEY")
            or os.environ.get("GOOGLE_API_KEY")
            or os.environ.get("GEMINI_TOKEN")
        )
        if not self.api_key:
            raise ValueError(
                "GEMINI_API_KEY is not configured. Please set the GEMINI_API_KEY environment variable."
            )

        self.base_url = (
            base_url
            or os.environ.get("GEMINI_BASE_URL")
            or DEFAULT_BASE_URL
        ).rstrip("/")

        self.default_model = (
            default_model
            or os.environ.get("GEMINI_MODEL")
            or os.environ.get("AI_MODEL")
            or DEFAULT_MODEL
        )
        self.timeout = timeout

    def _normalize_messages(self, messages: List[MessageInput]) -> List[Dict[str, Any]]:
        normalized = []
        for msg in messages:
            if isinstance(msg, ChatMessage):
                normalized.append(msg.to_dict())
            elif isinstance(msg, dict):
                role = str(msg.get("role", "user"))
                content = msg.get("content", "")
                if isinstance(content, list):
                    normalized.append({"role": role, "content": content})
                else:
                    normalized.append({"role": role, "content": str(content or "")})
            else:
                raise TypeError(f"Invalid message format: expected ChatMessage or dict, got {type(msg)}")
        return normalized

    def _get_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def chat(
        self,
        messages: List[MessageInput],
        *,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs: Any,
    ) -> ChatResponse:
        """Sends chat messages to Google Gemini and returns the parsed ChatResponse."""
        target_model = model or self.default_model
        payload: Dict[str, Any] = {
            "model": target_model,
            "messages": self._normalize_messages(messages),
        }
        if temperature is not None:
            payload["temperature"] = temperature
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        payload.update(kwargs)

        url = f"{self.base_url}/chat/completions"
        start_time = time.perf_counter()

        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(url, headers=self._get_headers(), json=payload)
        except httpx.TimeoutException as exc:
            raise TimeoutError(f"Gemini request timed out after {self.timeout}s") from exc
        except httpx.RequestError as exc:
            raise RuntimeError(f"Network error communicating with Gemini API: {exc}") from exc

        elapsed_ms = int((time.perf_counter() - start_time) * 1000)

        if response.status_code != 200:
            err_detail = ""
            try:
                err_json = response.json()
                if isinstance(err_json, list) and err_json:
                    err_detail = err_json[0].get("error", {}).get("message") or str(err_json)
                elif isinstance(err_json, dict):
                    err_detail = err_json.get("error", {}).get("message") or str(err_json)
            except Exception:
                err_detail = response.text[:200]

            if response.status_code == 401 or response.status_code == 403:
                raise PermissionError(
                    f"Gemini authentication failed ({response.status_code}). Please verify your GEMINI_API_KEY."
                )
            if response.status_code == 429:
                raise RuntimeError(
                    f"Gemini rate limit / quota exceeded (429): {err_detail}"
                )
            raise RuntimeError(
                f"Gemini API returned error {response.status_code}: {err_detail}"
            )

        try:
            data = response.json()
            content = data["choices"][0]["message"]["content"]
            usage = data.get("usage", {})
            tokens_in = usage.get("prompt_tokens")
            tokens_out = usage.get("completion_tokens")
        except (KeyError, IndexError, json.JSONDecodeError) as exc:
            raise ValueError(f"Failed to parse response from Gemini API: {exc}") from exc

        return ChatResponse(
            content=content,
            model=data.get("model", target_model),
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            latency_ms=elapsed_ms,
            raw_response=data,
            provider="gemini",
        )

    def stream(
        self,
        messages: List[MessageInput],
        *,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs: Any,
    ) -> Iterator[str]:
        """Streams generated tokens from Gemini line-by-line via SSE."""
        target_model = model or self.default_model
        payload: Dict[str, Any] = {
            "model": target_model,
            "messages": self._normalize_messages(messages),
            "stream": True,
        }
        if temperature is not None:
            payload["temperature"] = temperature
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        payload.update(kwargs)

        url = f"{self.base_url}/chat/completions"

        try:
            with httpx.Client(timeout=self.timeout) as client:
                with client.stream("POST", url, headers=self._get_headers(), json=payload) as response:
                    if response.status_code != 200:
                        if response.status_code == 401 or response.status_code == 403:
                            raise PermissionError(f"Gemini authentication failed ({response.status_code}).")
                        err_text = response.read().decode("utf-8", errors="ignore")[:200]
                        raise RuntimeError(f"Gemini API error {response.status_code} during stream: {err_text}")

                    for line in response.iter_lines():
                        if not line:
                            continue
                        if line.startswith("data: "):
                            data_str = line[6:].strip()
                            if data_str == "[DONE]":
                                break
                            try:
                                chunk = json.loads(data_str)
                                choices = chunk.get("choices") or []
                                if not choices:
                                    continue
                                delta = choices[0].get("delta", {})
                                text = delta.get("content", "")
                                if text:
                                    yield text
                            except (json.JSONDecodeError, IndexError, AttributeError):
                                continue
        except httpx.RequestError as exc:
            raise RuntimeError(f"Streaming error from Gemini API: {exc}") from exc

    def embed(
        self,
        texts: List[str],
        *,
        model: Optional[str] = None,
        **kwargs: Any,
    ) -> List[List[float]]:
        """Embeddings are not implemented for Gemini in this piece."""
        raise NotImplementedError("Embeddings are not implemented for Gemini provider in this piece.")
