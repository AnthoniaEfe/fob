"""Non-hashed tool output and timeout limits."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

TRUNCATION_MARKER = "\n...[truncated]...\n"


class ToolLimits(BaseModel):
    """Limits applied when formatting tool observations.

    Not part of ``ExperimentConfig`` / the config hash. Token-based truncation
    waits for M4/M5.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    max_output_chars: int = Field(default=20_000, ge=1)
    default_timeout_seconds: float = Field(default=30.0, gt=0)
    run_tests_timeout_seconds: float = Field(default=120.0, gt=0)


def truncate_output(text: str, *, limits: ToolLimits) -> tuple[str, bool]:
    """Truncate ``text`` to ``limits.max_output_chars``, appending a marker."""
    if len(text) <= limits.max_output_chars:
        return text, False
    keep = max(0, limits.max_output_chars - len(TRUNCATION_MARKER))
    return text[:keep] + TRUNCATION_MARKER, True
