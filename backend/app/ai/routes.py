# owner: AI
"""``POST /api/ai/compile`` (documented in docs/api-contract.md §8)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from ..schemas.ai import AICompileRequest, AICompileResponse
from .llm_client import LazyLLMClient, LLMClient
from .pipeline import compile_source

router = APIRouter(prefix="/api/ai", tags=["ai"])


def get_llm() -> LLMClient:
    """FastAPI dependency; tests override it with a fake."""
    return LazyLLMClient()


@router.post(
    "/compile",
    response_model=AICompileResponse,
    summary="Compile Python or C into MicroArch assembly (LLM + simulator verification)",
    responses={
        422: {"description": "Malformed body"},
        502: {"description": "The LLM provider failed"},
        503: {"description": "LLM not configured (env vars) or no C compiler installed"},
    },
)
def compile_endpoint(
    request: AICompileRequest, llm: LLMClient = Depends(get_llm)
) -> AICompileResponse:
    return compile_source(request.source_code, request.language, llm)
