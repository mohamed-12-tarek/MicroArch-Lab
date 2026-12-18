# owner: AI
from __future__ import annotations

import httpx
import pytest

from app.ai.config import load_llm_settings
from app.ai.errors import LLMNotConfiguredError, LLMUpstreamError
from app.ai.llm_client import build_llm_client

SECRET = "sk-super-secret-123"


def settings(provider="gemini"):
    return load_llm_settings({"MICROARCH_LLM_PROVIDER": provider, "MICROARCH_LLM_MODEL": "m-1",
                              "GEMINI_API_KEY": SECRET, "GROQ_API_KEY": SECRET,
                              "NVIDIA_API_KEY": SECRET})


def client_with(handler, provider="gemini"):
    http = httpx.Client(transport=httpx.MockTransport(handler))
    return build_llm_client(settings(provider), http)


@pytest.mark.parametrize("env,needle", [
    ({}, "MICROARCH_LLM_PROVIDER"),
    ({"MICROARCH_LLM_PROVIDER": "openai"}, "MICROARCH_LLM_PROVIDER"),
    ({"MICROARCH_LLM_PROVIDER": "gemini"}, "GEMINI_API_KEY"),
    ({"MICROARCH_LLM_PROVIDER": "groq", "GROQ_API_KEY": "k"}, "MICROARCH_LLM_MODEL"),
    ({"MICROARCH_LLM_PROVIDER": "nvidia", "MICROARCH_LLM_MODEL": "m"}, "NVIDIA_API_KEY"),
])
def test_missing_configuration_is_reported(env, needle):
    with pytest.raises(LLMNotConfiguredError, match=needle):
        load_llm_settings(env)


def test_settings_repr_hides_the_key():
    assert SECRET not in repr(settings())


def test_gemini_request_shape_and_key_in_header_only():
    seen = {}

    def handler(request: httpx.Request):
        seen["url"], seen["key"], seen["body"] = str(request.url), request.headers.get("x-goog-api-key"), request.read()
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "hello"}]}}]})

    out = client_with(handler).complete("sys", [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "yo"}])
    assert out == "hello"
    assert seen["url"].endswith("/models/m-1:generateContent") and SECRET not in seen["url"]
    assert seen["key"] == SECRET
    assert b'"model"' in seen["body"] and b"system_instruction" in seen["body"]  # assistant role -> "model"


def test_groq_request_shape():
    seen = {}

    def handler(request: httpx.Request):
        seen["auth"], seen["body"] = request.headers.get("authorization"), request.read()
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    assert client_with(handler, "groq").complete("sys", [{"role": "user", "content": "hi"}]) == "ok"
    assert seen["auth"] == f"Bearer {SECRET}" and b'"system"' in seen["body"]


def test_nvidia_request_shape():
    seen = {}

    def handler(request: httpx.Request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = request.read()
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    assert client_with(handler, "nvidia").complete("sys", [{"role": "user", "content": "hi"}]) == "ok"
    assert seen["url"] == "https://integrate.api.nvidia.com/v1/chat/completions"
    assert seen["auth"] == f"Bearer {SECRET}"
    assert b'"model":"m-1"' in seen["body"] and b'"system"' in seen["body"]


def test_overloaded_503_is_retried(monkeypatch):
    calls = {"count": 0}

    def handler(request: httpx.Request):
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(503, json={"type": "Overloaded"})
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    monkeypatch.setattr("app.ai.llm_client.time.sleep", lambda seconds: None)
    assert client_with(handler, "nvidia").complete("sys", [{"role": "user", "content": "hi"}]) == "ok"
    assert calls["count"] == 2


def test_rate_limit_is_retried(monkeypatch):
    calls = {"count": 0}

    def handler(request: httpx.Request):
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(429, text="slow down", headers={"retry-after": "1"})
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    monkeypatch.setattr("app.ai.llm_client.time.sleep", lambda seconds: None)
    assert client_with(handler, "groq").complete("sys", [{"role": "user", "content": "hi"}]) == "ok"
    assert calls["count"] == 2


@pytest.mark.parametrize("provider", ["gemini", "groq", "nvidia"])
def test_http_errors_never_leak_the_key(provider):
    handler = lambda request: httpx.Response(401, text=f"bad key {SECRET}")
    with pytest.raises(LLMUpstreamError) as info:
        client_with(handler, provider).complete("s", [{"role": "user", "content": "x"}])
    assert "401" in str(info.value) and SECRET not in str(info.value)


@pytest.mark.parametrize("provider,payload", [("gemini", {"candidates": []}), ("groq", {"choices": []}), ("nvidia", {"choices": []}), ("gemini", {"candidates": [{"content": {"parts": [{"text": " "}]}}]})])
def test_empty_or_malformed_answers_are_errors(provider, payload):
    handler = lambda request: httpx.Response(200, json=payload)
    with pytest.raises(LLMUpstreamError):
        client_with(handler, provider).complete("s", [{"role": "user", "content": "x"}])


def test_timeout_becomes_an_upstream_error():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(LLMUpstreamError, match="timed out"):
        client_with(handler).complete("s", [{"role": "user", "content": "x"}])
