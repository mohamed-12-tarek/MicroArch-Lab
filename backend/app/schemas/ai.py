# owner: AI
"""Pydantic models for ``POST /api/ai/compile`` (see docs/api-contract.md §8)."""

from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator

from ..ai.config import MAX_SOURCE_CHARS
from .instruction import ErrorItem


class AICompileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_code: str = Field(
        ...,
        max_length=MAX_SOURCE_CHARS,
        description="One Python or C function.",
        examples=["def f(a, b):\n    return a + b"],
    )
    language: Literal["python", "c"]

    @field_validator("language", mode="before")
    @classmethod
    def _lower(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


class VerificationModel(BaseModel):
    status: Literal["passed", "failed", "unverified"]
    reason: Optional[str] = None
    cases_checked: int = 0


class HazardNote(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    kind: str = Field(..., description="load-use | forwarding")
    # Stored as ``register_name`` because ``register`` shadows a BaseModel
    # attribute (same pattern as ForwardModel); the JSON key stays ``register``.
    register_name: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("register", "register_name"),
        serialization_alias="register",
    )
    load: Optional[str] = None
    consumer: Optional[str] = None
    resolved: Optional[bool] = None
    explanation: str


class AICompileResponse(BaseModel):
    success: bool = Field(
        ..., description="true only when assembly is returned (verification passed or unverified)"
    )
    language: str
    assembly: Optional[str] = Field(None, description="null unless success")
    cycles_before: Optional[int] = None
    cycles_after: Optional[int] = None
    stalls_before: Optional[int] = None
    stalls_after: Optional[int] = None
    optimized: bool = False
    hazards: List[HazardNote] = Field(default_factory=list)
    verification: Optional[VerificationModel] = Field(
        None, description="null when the pipeline stopped before verification"
    )
    attempts: int = Field(0, description="LLM translation attempts used (1 + repairs)")
    errors: List[ErrorItem] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
