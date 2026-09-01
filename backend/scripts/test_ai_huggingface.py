"""Standalone developer test script for Hugging Face Router AI service (Piece 9.2)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

# Add backend directory to sys.path
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Optionally read .env from repo root if HF_TOKEN is not in os.environ
if "HF_TOKEN" not in os.environ:
    repo_root = BACKEND_DIR.parent
    env_file = repo_root / ".env"
    if env_file.exists():
        try:
            import environ
            env = environ.Env()
            environ.Env.read_env(env_file)
            if "HF_TOKEN" in env:
                os.environ["HF_TOKEN"] = env("HF_TOKEN")
        except Exception:
            pass

from apps.ai.services.huggingface import HuggingFaceAIService, DEFAULT_MODEL, DEFAULT_BASE_URL


def main() -> int:
    print("=" * 60)
    print("Hugging Face Router AI Provider Connectivity Test")
    print("=" * 60)

    if not os.environ.get("HF_TOKEN"):
        print("\n[ERROR] HF_TOKEN environment variable is missing.")
        print("Please configure HF_TOKEN in your environment or in the root .env file.")
        return 1

    base_url = os.environ.get("HF_BASE_URL", DEFAULT_BASE_URL)
    model = os.environ.get("AI_MODEL", DEFAULT_MODEL)

    print(f"Base URL: {base_url}")
    print(f"Model:    {model}")
    print("Auth:     HF_TOKEN configured (hidden)")
    print("-" * 60)

    try:
        service = HuggingFaceAIService(base_url=base_url, default_model=model)
    except Exception as exc:
        print(f"\n[ERROR] Failed to instantiate HuggingFaceAIService: {exc}")
        return 1

    test_prompt = "Explain SQL injection in three concise sentences."
    print(f"Prompt:   '{test_prompt}'\n")
    print("Sending request to Hugging Face Router...")

    try:
        messages = [
            {"role": "system", "content": "You are a professional cybersecurity expert."},
            {"role": "user", "content": test_prompt},
        ]
        response = service.chat(messages, temperature=0.3, max_tokens=256)

        print("\n[SUCCESS] Response received from model:")
        print("=" * 60)
        print(response.content.strip())
        print("=" * 60)
        print(f"Model:      {response.model}")
        print(f"Latency:    {response.latency_ms} ms")
        if response.tokens_in is not None or response.tokens_out is not None:
            print(f"Tokens:     in={response.tokens_in}, out={response.tokens_out}")
        print("=" * 60)
        return 0

    except PermissionError as exc:
        print(f"\n[AUTH ERROR] Authentication failed: {exc}")
        return 1
    except TimeoutError as exc:
        print(f"\n[TIMEOUT ERROR] Request timed out: {exc}")
        return 1
    except Exception as exc:
        print(f"\n[ERROR] Request failed: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
