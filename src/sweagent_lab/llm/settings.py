"""Non-hashed LLM client settings (timeouts / retries)."""

from pydantic import BaseModel, ConfigDict, Field


class LLMClientSettings(BaseModel):
    """Client-side limits. Not part of the experiment config hash."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    timeout_seconds: float = Field(default=60.0, gt=0)
    max_retries: int = Field(default=3, ge=0)
    backoff_base_seconds: float = Field(default=0.5, gt=0)
    backoff_cap_seconds: float = Field(default=8.0, gt=0)
