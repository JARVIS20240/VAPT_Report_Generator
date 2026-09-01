"""Unit and integration tests for GroqAIService, GeminiAIService, and FallbackAIService (automatic failover)."""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest
import httpx
from django.test import TestCase

from apps.ai.models import AICall
from apps.ai.services.base import ChatMessage, ChatResponse
from apps.ai.services.gemini import GeminiAIService
from apps.ai.services.groq import GroqAIService
from apps.ai.services.huggingface import HuggingFaceAIService
from apps.ai.services.fallback import FallbackAIService
from apps.ai.services import get_ai_service


class TestGeminiAIService(TestCase):
    """Unit tests for GeminiAIService implementation."""

    def test_missing_api_key_raises_value_error(self):
        with patch.dict("os.environ", {}, clear=True):
            with pytest.raises(ValueError, match="GEMINI_API_KEY is not configured"):
                GeminiAIService()

    def test_init_with_explicit_key_and_model(self):
        service = GeminiAIService(
            api_key="AQ.test_key",
            base_url="https://generativelanguage.googleapis.com/v1beta/openai",
            default_model="gemini-3.5-flash",
        )
        assert service.api_key == "AQ.test_key"
        assert service.base_url == "https://generativelanguage.googleapis.com/v1beta/openai"
        assert service.default_model == "gemini-3.5-flash"
        assert service.provider_name == "gemini"

    @patch("httpx.Client.post")
    def test_chat_successful_response(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "id": "chatcmpl-gemini-123",
            "model": "gemini-3.5-flash",
            "choices": [{"message": {"role": "assistant", "content": "Gemini response text"}}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 8},
        }
        mock_post.return_value = mock_resp

        service = GeminiAIService(api_key="AQ.test_key")
        messages = [{"role": "user", "content": "Hello"}]
        result = service.chat(messages)

        assert isinstance(result, ChatResponse)
        assert result.content == "Gemini response text"
        assert result.model == "gemini-3.5-flash"
        assert result.provider == "gemini"
        assert result.tokens_in == 12
        assert result.tokens_out == 8

    @patch("httpx.Client.post")
    def test_chat_unauthorized_401_raises_permission_error(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 401
        mock_resp.json.return_value = {"error": {"message": "Invalid API key"}}
        mock_post.return_value = mock_resp

        service = GeminiAIService(api_key="AQ.invalid_key")
        with pytest.raises(PermissionError, match="Gemini authentication failed"):
            service.chat([{"role": "user", "content": "Hello"}])


class TestGroqAIService(TestCase):
    """Unit tests for GroqAIService implementation."""

    def test_missing_api_key_raises_value_error(self):
        with patch.dict("os.environ", {}, clear=True):
            with pytest.raises(ValueError, match="GROQ_API_KEY is not configured"):
                GroqAIService()

    def test_init_with_explicit_key_and_model(self):
        service = GroqAIService(
            api_key="gsk_test_123",
            base_url="https://api.groq.com/openai/v1",
            default_model="qwen/qwen3.8-27b",
        )
        assert service.api_key == "gsk_test_123"
        assert service.base_url == "https://api.groq.com/openai/v1"
        assert service.default_model == "qwen/qwen3.8-27b"
        assert service.provider_name == "groq"

    @patch("httpx.Client.post")
    def test_chat_successful_response(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "id": "chatcmpl-123",
            "model": "qwen/qwen3.8-27b",
            "choices": [{"message": {"role": "assistant", "content": "Groq response text"}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        }
        mock_post.return_value = mock_resp

        service = GroqAIService(api_key="gsk_test")
        messages = [{"role": "user", "content": "Hello"}]
        result = service.chat(messages)

        assert isinstance(result, ChatResponse)
        assert result.content == "Groq response text"
        assert result.model == "qwen/qwen3.8-27b"
        assert result.provider == "groq"
        assert result.tokens_in == 10
        assert result.tokens_out == 5

    @patch("httpx.Client.post")
    def test_chat_unauthorized_401_raises_permission_error(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 401
        mock_resp.json.return_value = {"error": {"message": "Invalid API key"}}
        mock_post.return_value = mock_resp

        service = GroqAIService(api_key="gsk_invalid")
        with pytest.raises(PermissionError, match="Groq authentication failed"):
            service.chat([{"role": "user", "content": "Hello"}])

    @patch("httpx.Client.post")
    def test_chat_rate_limit_429_raises_runtime_error(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 429
        mock_resp.json.return_value = {"error": {"message": "Rate limit exceeded"}}
        mock_post.return_value = mock_resp

        service = GroqAIService(api_key="gsk_test")
        with pytest.raises(RuntimeError, match="Groq rate limit exceeded"):
            service.chat([{"role": "user", "content": "Hello"}])


class TestFallbackAIService(TestCase):
    """Unit tests for multi-provider FallbackAIService."""

    def test_init_raises_if_no_keys_configured(self):
        with patch.dict("os.environ", {}, clear=True):
            with pytest.raises(ValueError, match="No AI providers configured"):
                FallbackAIService()

    def test_primary_succeeds_uses_primary(self):
        mock_primary = MagicMock()
        mock_primary.provider_name = "huggingface"
        mock_primary.default_model = "Qwen/Qwen3-4B-Instruct-2507:nscale"
        mock_primary.chat.return_value = ChatResponse(
            content="Primary success",
            model="Qwen/Qwen3-4B-Instruct-2507:nscale",
            provider="huggingface",
        )

        mock_fallback = MagicMock()
        mock_fallback.provider_name = "gemini"

        service = FallbackAIService(primary=mock_primary, fallback=mock_fallback)
        resp = service.chat([{"role": "user", "content": "Hi"}])

        assert resp.content == "Primary success"
        assert service.last_provider == "huggingface"
        assert mock_primary.chat.called
        assert not mock_fallback.chat.called

    def test_primary_fails_falls_back_to_secondary(self):
        mock_primary = MagicMock()
        mock_primary.provider_name = "huggingface"
        mock_primary.chat.side_effect = RuntimeError("Hugging Face API returned error 402: Credits depleted")

        mock_fallback = MagicMock()
        mock_fallback.provider_name = "gemini"
        mock_fallback.default_model = "gemini-3.5-flash"
        mock_fallback.chat.return_value = ChatResponse(
            content="Fallback Gemini success",
            model="gemini-3.5-flash",
            provider="gemini",
        )

        service = FallbackAIService(primary=mock_primary, fallback=mock_fallback)
        resp = service.chat([{"role": "user", "content": "Hi"}])

        assert resp.content == "Fallback Gemini success"
        assert resp.provider == "gemini"
        assert service.last_provider == "gemini"
        assert mock_primary.chat.called
        assert mock_fallback.chat.called

    def test_both_fail_raises_composite_error(self):
        mock_primary = MagicMock()
        mock_primary.provider_name = "huggingface"
        mock_primary.chat.side_effect = RuntimeError("HF 402 Quota exceeded")

        mock_fallback = MagicMock()
        mock_fallback.provider_name = "gemini"
        mock_fallback.chat.side_effect = RuntimeError("Gemini 429 Rate limit")

        service = FallbackAIService(primary=mock_primary, fallback=mock_fallback)
        with pytest.raises(RuntimeError, match="All AI providers failed"):
            service.chat([{"role": "user", "content": "Hi"}])

    def test_stream_primary_succeeds(self):
        mock_primary = MagicMock()
        mock_primary.provider_name = "huggingface"
        mock_primary.stream.return_value = iter(["Hello", " ", "World"])

        mock_fallback = MagicMock()
        mock_fallback.provider_name = "gemini"

        service = FallbackAIService(primary=mock_primary, fallback=mock_fallback)
        chunks = list(service.stream([{"role": "user", "content": "Hi"}]))

        assert chunks == ["Hello", " ", "World"]
        assert service.last_provider == "huggingface"
        assert not mock_fallback.stream.called

    def test_stream_primary_fails_falls_back_to_secondary(self):
        mock_primary = MagicMock()
        mock_primary.provider_name = "huggingface"
        mock_primary.stream.side_effect = RuntimeError("HF Stream 402 error")

        mock_fallback = MagicMock()
        mock_fallback.provider_name = "gemini"
        mock_fallback.stream.return_value = iter(["Gemini", " ", "Stream"])

        service = FallbackAIService(primary=mock_primary, fallback=mock_fallback)
        chunks = list(service.stream([{"role": "user", "content": "Hi"}]))

        assert chunks == ["Gemini", " ", "Stream"]
        assert service.last_provider == "gemini"
        assert mock_fallback.stream.called


class TestGetAIServiceResolver(TestCase):
    """Tests for get_ai_service resolution logic."""

    @patch.dict("os.environ", {"GEMINI_API_KEY": "AQ.test", "HF_TOKEN": "hf_test"})
    def test_resolver_defaults_to_fallback_service(self):
        service = get_ai_service()
        assert isinstance(service, FallbackAIService)

    @patch.dict("os.environ", {"GEMINI_API_KEY": "AQ.test", "AI_PROVIDER": "gemini"})
    def test_resolver_explicit_gemini(self):
        service = get_ai_service()
        assert isinstance(service, GeminiAIService)

    @patch.dict("os.environ", {"GROQ_API_KEY": "gsk_test", "AI_PROVIDER": "groq"})
    def test_resolver_explicit_groq(self):
        service = get_ai_service()
        assert isinstance(service, GroqAIService)

    @patch.dict("os.environ", {"HF_TOKEN": "hf_test", "AI_PROVIDER": "huggingface"})
    def test_resolver_explicit_huggingface(self):
        service = get_ai_service()
        assert isinstance(service, HuggingFaceAIService)
