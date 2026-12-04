# owner: AI
"""Errors raised by the AI package.

They derive from :class:`app.core.errors.MicroArchError`, so the existing
handler in ``app/main.py`` already turns them into ``{"detail", "type"}`` JSON.
"""

from __future__ import annotations

from ..core.errors import MicroArchError


class AIError(MicroArchError):
    error_type = "internal"
    status_code = 500


class LLMNotConfiguredError(AIError):
    """No provider / key / model in the environment."""

    status_code = 503


class LLMUpstreamError(AIError):
    """The LLM provider failed, timed out or returned nothing usable."""

    status_code = 502


class ReferenceError_(AIError):  # noqa: N801 - avoid shadowing the builtin
    """The *original* program could not be executed (timeout, crash, bad output)."""

    status_code = 422


class ToolchainUnavailable(AIError):
    """A tool needed to run the original program (gcc) is not installed."""

    status_code = 503
