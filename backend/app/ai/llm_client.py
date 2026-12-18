# owner: AI
"""Minimal LLM clients (Gemini and Groq) over plain HTTP with ``httpx``.

The pipeline only needs one thing: ``complete(system, messages) -> str``.
Tests inject a fake implementing the same protocol, so CI never needs a key.
"""

from __future__ import annotations

import time
from typing import Any, Dict, Optional, Protocol, Sequence

import httpx

from .config import LLMSettings, load_llm_settings
from .errors import LLMUpstreamError

Message = Dict[str, str]  # {"role": "user" | "assistant", "content": "..."}

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
NVIDIA_URL = "https://integrate.api.nvidia.com/v1/chat/completions"

# Free tiers rate-limit tokens per minute, and one translation prompt is large.
# Waiting a few seconds is much better than failing the whole compile.
RATE_LIMIT_RETRIES = 2
RATE_LIMIT_BASE_DELAY_S = 4.0


class LLMClient(Protocol):
    def complete(self, system: str, messages: Sequence[Message]) -> str: ...


def _redact(text: str, secret: str) -> str:
    return text.replace(secret, "***") if secret else text


class _HttpClient:
    def __init__(self, settings: LLMSettings, http_client: Optional[httpx.Client] = None):
        self._settings = settings
        self._http = http_client

    def _post(self, url: str, headers: Dict[str, str], body: Dict[str, Any]) -> Dict[str, Any]:
        secret = self._settings.api_key
        response: Optional[httpx.Response] = None
        for attempt in range(RATE_LIMIT_RETRIES + 1):
            try:
                if self._http is not None:
                    response = self._http.post(url, headers=headers, json=body)
                else:
                    response = httpx.post(
                        url, headers=headers, json=body, timeout=self._settings.timeout_s
                    )
            except httpx.TimeoutException as exc:
                raise LLMUpstreamError("The LLM request timed out.") from exc
            except httpx.HTTPError as exc:
                raise LLMUpstreamError(
                    _redact(f"Could not reach the LLM provider: {type(exc).__name__}", secret)
                ) from exc

            # 429 = rate limited, 503 = provider overloaded (e.g. NVIDIA NIM queue full).
            if response.status_code not in (429, 503) or attempt == RATE_LIMIT_RETRIES:
                break
            delay = RATE_LIMIT_BASE_DELAY_S * (attempt + 1)
            retry_after = response.headers.get("retry-after", "").strip()
            if retry_after.isdigit():
                delay = min(float(retry_after), 15.0)
            time.sleep(delay)

        assert response is not None
        if response.status_code >= 400:
            detail = _redact(response.text[:300], secret)
            raise LLMUpstreamError(
                f"LLM provider returned HTTP {response.status_code}: {detail}"
            )
        try:
            return response.json()
        except ValueError as exc:
            raise LLMUpstreamError("LLM provider returned a non-JSON body.") from exc


class GeminiClient(_HttpClient):
    def complete(self, system: str, messages: Sequence[Message]) -> str:
        body = {
            "system_instruction": {"parts": [{"text": system}]},
            "contents": [
                {
                    "role": "model" if m["role"] == "assistant" else "user",
                    "parts": [{"text": m["content"]}],
                }
                for m in messages
            ],
            "generationConfig": {"temperature": 0.2},
        }
        # The key goes in a header, never in the URL, so it cannot leak through
        # exception messages or access logs.
        data = self._post(
            GEMINI_URL.format(model=self._settings.model),
            {"x-goog-api-key": self._settings.api_key, "Content-Type": "application/json"},
            body,
        )
        try:
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(part.get("text", "") for part in parts)
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMUpstreamError("Gemini returned no usable candidate.") from exc
        if not text.strip():
            raise LLMUpstreamError("Gemini returned an empty answer.")
        return text


class _OpenAICompatibleClient(_HttpClient):
    """Client for providers with an OpenAI-style /chat/completions API."""

    url = ""
    label = "LLM"

    def complete(self, system: str, messages: Sequence[Message]) -> str:
        body = {
            "model": self._settings.model,
            "temperature": 0.2,
            "messages": [{"role": "system", "content": system}, *messages],
        }
        data = self._post(
            self.url,
            {
                "Authorization": f"Bearer {self._settings.api_key}",
                "Content-Type": "application/json",
            },
            body,
        )
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMUpstreamError(f"{self.label} returned no usable choice.") from exc
        if not text.strip():
            raise LLMUpstreamError(f"{self.label} returned an empty answer.")
        return text


class GroqClient(_OpenAICompatibleClient):
    url = GROQ_URL
    label = "Groq"


class NvidiaClient(_OpenAICompatibleClient):
    url = NVIDIA_URL
    label = "NVIDIA"


def build_llm_client(
    settings: LLMSettings, http_client: Optional[httpx.Client] = None
) -> LLMClient:
    if settings.provider == "gemini":
        return GeminiClient(settings, http_client)
    if settings.provider == "groq":
        return GroqClient(settings, http_client)
    if settings.provider == "nvidia":
        return NvidiaClient(settings, http_client)
    raise LLMUpstreamError(f"Unsupported LLM provider: {settings.provider}")


class LazyLLMClient:
    """Reads the environment on first use.

    That way a request the pre-checks reject ("multiplication is not
    supported") answers normally even when no key is configured.
    """

    def __init__(self) -> None:
        self._client: Optional[LLMClient] = None

    def complete(self, system: str, messages: Sequence[Message]) -> str:
        if self._client is None:
            self._client = build_llm_client(load_llm_settings())
        return self._client.complete(system, messages)
