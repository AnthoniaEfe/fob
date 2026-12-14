"""Tool protocol and structured results."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field


class ToolResult(BaseModel):
    """Structured tool outcome. Tools must not raise into the agent loop."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    ok: bool
    output: str = ""
    error: str | None = None
    truncated: bool = False


@runtime_checkable
class Tool(Protocol):
    """One agent-callable tool backed by a sandbox."""

    @property
    def name(self) -> str:
        """Stable tool name used in function calling."""

    @property
    def description(self) -> str:
        """Human-readable description for the LLM."""

    @property
    def parameters_schema(self) -> dict[str, object]:
        """JSON Schema object for the tool parameters."""

    def run(self, arguments: Mapping[str, object]) -> ToolResult:
        """Execute the tool. Must catch errors and return ``ToolResult``."""


class FunctionSchema(BaseModel):
    """OpenAI-style function-calling schema entry."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    type: str = Field(default="function")
    function: dict[str, object]
