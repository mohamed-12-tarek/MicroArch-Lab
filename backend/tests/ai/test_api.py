# owner: AI
"""HTTP-level tests for POST /api/ai/compile."""

from __future__ import annotations

import pytest

from app.ai.routes import get_llm
from app.main import app

from .fakes import ADD_ASM, ADD_PARAMS, ADD_PY, ADD_RET, FakeLLM, answer


@pytest.fixture()
def with_llm():
    def install(llm):
        app.dependency_overrides[get_llm] = lambda: llm
        return llm

    yield install
    app.dependency_overrides.pop(get_llm, None)


def test_compile_happy_path(client, with_llm):
    with_llm(FakeLLM([answer(ADD_ASM, ADD_PARAMS, ADD_RET)]))
    r = client.post("/api/ai/compile", json={"source_code": ADD_PY, "language": "python"})
    body = r.json()
    assert r.status_code == 200
    assert body["success"] is True and body["assembly"] == ADD_ASM
    assert body["verification"] == {"status": "passed", "reason": None, "cases_checked": 7}
    assert {"cycles_before", "cycles_after", "stalls_before", "stalls_after", "hazards"} <= set(body)
    assert body["hazards"][0]["kind"] == "forwarding"


def test_language_is_case_insensitive(client, with_llm):
    with_llm(FakeLLM([answer(ADD_ASM, ADD_PARAMS, ADD_RET)]))
    assert client.post("/api/ai/compile", json={"source_code": ADD_PY, "language": "Python"}).json()["success"]


def test_unsupported_is_a_normal_200_result(client, with_llm):
    with_llm(FakeLLM([]))
    r = client.post("/api/ai/compile", json={"source_code": "def f(a, b):\n    return a * b", "language": "python"})
    assert r.status_code == 200
    body = r.json()
    assert body["success"] is False and body["assembly"] is None
    assert body["errors"][0]["type"] == "unsupported"


def test_failed_verification_has_no_assembly(client, with_llm):
    with_llm(FakeLLM([answer("ADD R3, R1, R2\nADDI R3, R3, 1", ADD_PARAMS, ADD_RET)]))
    body = client.post("/api/ai/compile", json={"source_code": ADD_PY, "language": "python"}).json()
    assert body["success"] is False and body["assembly"] is None
    assert body["verification"]["status"] == "failed"


@pytest.mark.parametrize("payload", [
    {"source_code": "x", "language": "rust"},
    {"source_code": "x"},
    {"language": "python"},
    {"source_code": "x" * 4001, "language": "python"},
    {"source_code": "x", "language": "python", "extra": 1},
])
def test_malformed_requests_are_422(client, payload):
    assert client.post("/api/ai/compile", json=payload).status_code == 422


def test_not_configured_is_503_with_a_helpful_message(client, monkeypatch):
    for var in ("MICROARCH_LLM_PROVIDER", "GEMINI_API_KEY", "GROQ_API_KEY", "MICROARCH_LLM_MODEL"):
        monkeypatch.delenv(var, raising=False)
    r = client.post("/api/ai/compile", json={"source_code": ADD_PY, "language": "python"})
    assert r.status_code == 503 and "MICROARCH_LLM_PROVIDER" in r.json()["detail"]


def test_unsupported_source_needs_no_key(client, monkeypatch):
    monkeypatch.delenv("MICROARCH_LLM_PROVIDER", raising=False)
    r = client.post("/api/ai/compile", json={"source_code": "def f(a):\n    return a / 2", "language": "python"})
    assert r.status_code == 200 and r.json()["errors"][0]["type"] == "unsupported"


def test_existing_endpoints_are_unchanged(client):
    assert client.get("/api/health").status_code == 200
    r = client.post("/api/simulate", json={"code": "ADDI R1, R0, 5\nADD R2, R1, R1"})
    assert r.status_code == 200 and r.json()["success"] is True
