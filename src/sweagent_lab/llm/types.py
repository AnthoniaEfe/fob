"""Provider-agnostic LLM message and response types."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Role = Literal["system", "user", "assistant", "tool"]


class ToolCallRequest(BaseModel):
    """A model-requested tool invocation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    name: str
    arguments: str = Field(description="JSON object encoded as a string.")


class ChatMessage(BaseModel):
    """One chat message in the LLM conversation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    role: Role
    content: str | None = None
    name: str | None = None
    tool_call_id: str | None = None
    tool_calls: list[ToolCallRequest] | None = None


class TokenUsage(BaseModel):
    """Token counts for one completion."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)


class LLMResponse(BaseModel):
    """Normalized completion result."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    message: ChatMessage
    tool_calls: list[ToolCallRequest] = Field(default_factory=list)
    usage: TokenUsage
    cost_usd: float = Field(ge=0)
    latency_ms: float = Field(ge=0)
    cached: bool = False
    finish_reason: str | None = None
    raw: dict[str, Any] | None = None
