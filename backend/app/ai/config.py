# owner: AI
"""Limits and environment-based settings for the AI compiler.

Secrets are read from the environment. For local development they can also be
put in ``backend/.env`` (gitignored), which is loaded once at import time.
Nothing here is ever logged, returned in a response, or written to disk.

    MICROARCH_LLM_PROVIDER   gemini | groq | nvidia
    MICROARCH_LLM_MODEL      model id (required: model names change often)
    GEMINI_API_KEY           when provider = gemini
    GROQ_API_KEY             when provider = groq
    NVIDIA_API_KEY           when provider = nvidia (NVIDIA NIM, OpenAI-compatible)
    MICROARCH_LLM_TIMEOUT    seconds per LLM call (default 60)
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional

from dotenv import load_dotenv

from .errors import LLMNotConfiguredError

# Local convenience: read backend/.env (gitignored) if it exists. Values that
# are already set in the real environment always win.
load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)

# --- pipeline limits -------------------------------------------------------
MAX_SOURCE_CHARS = 4000
MAX_REPAIR_ATTEMPTS = 3  # after the first answer
MAX_SCHEDULE_ATTEMPTS = 2
MAX_LOOP_BOUND = 64  # trip count of one `for`
MAX_LOOP_NEST_PRODUCT = 128  # total unrolled iterations of nested loops
MAX_ARRAY_LENGTH = 32

# --- sandbox limits (reference execution of the original code) -------------
SANDBOX_TIMEOUT_S = 5
SANDBOX_MEMORY_MB = 256
COMPILE_TIMEOUT_S = 20

PROVIDERS = ("gemini", "groq", "nvidia")
KEY_VARS = {
    "gemini": "GEMINI_API_KEY",
    "groq": "GROQ_API_KEY",
    "nvidia": "NVIDIA_API_KEY",
}


@dataclass(frozen=True)
class LLMSettings:
    provider: str
    model: str
    api_key: str = ""
    timeout_s: float = 60.0

    def __repr__(self) -> str:  # never print the key
        return f"LLMSettings(provider={self.provider!r}, model={self.model!r}, api_key=***)"


def load_llm_settings(env: Optional[Mapping[str, str]] = None) -> LLMSettings:
    env = os.environ if env is None else env
    provider = (env.get("MICROARCH_LLM_PROVIDER") or "").strip().lower()
    if provider not in PROVIDERS:
        raise LLMNotConfiguredError(
            "AI compiler is not configured: set MICROARCH_LLM_PROVIDER to one of "
            f"{', '.join(PROVIDERS)}."
        )
    key_var = KEY_VARS[provider]
    api_key = (env.get(key_var) or "").strip()
    if not api_key:
        raise LLMNotConfiguredError(
            f"AI compiler is not configured: environment variable {key_var} is empty."
        )
    model = (env.get("MICROARCH_LLM_MODEL") or "").strip()
    if not model:
        raise LLMNotConfiguredError(
            "AI compiler is not configured: set MICROARCH_LLM_MODEL "
            "(model names change often, so there is no built-in default)."
        )
    try:
        timeout = float(env.get("MICROARCH_LLM_TIMEOUT") or 60)
    except ValueError:
        timeout = 60.0
    return LLMSettings(provider=provider, model=model, api_key=api_key, timeout_s=timeout)
