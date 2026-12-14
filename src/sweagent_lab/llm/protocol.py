"""LLMClient protocol."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Protocol, runtime_checkable

from sweagent_lab.llm.types import ChatMessage, LLMResponse

OnCallCallback = Callable[[LLMResponse], None]


@runtime_checkable
class LLMClient(Protocol):
    """Single entry point for chat completions with optional tools."""

    def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        tools: list[dict[str, object]] | None = None,
        tool_choice: str | dict[str, object] | None = None,
    ) -> LLMResponse:
        """Run one chat completion (with cache / retry when configured)."""
