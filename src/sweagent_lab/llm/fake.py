"""Scripted LLM client for deterministic tests."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence

from sweagent_lab.llm.types import ChatMessage, LLMResponse

ScriptItem = LLMResponse | Callable[[Sequence[ChatMessage]], LLMResponse]


class FakeLLMClient:
    """Returns scripted responses in order. Raises when the script is exhausted."""

    def __init__(self, script: Iterable[ScriptItem] | None = None) -> None:
        self._script: list[ScriptItem] = list(script or [])
        self.calls: list[list[ChatMessage]] = []

    def enqueue(self, item: ScriptItem) -> None:
        """Append one scripted response or callable."""
        self._script.append(item)

    def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        tools: list[dict[str, object]] | None = None,
        tool_choice: str | dict[str, object] | None = None,
    ) -> LLMResponse:
        del tools, tool_choice
        snapshot = list(messages)
        self.calls.append(snapshot)
        if not self._script:
            raise RuntimeError("FakeLLMClient script exhausted")
        item = self._script.pop(0)
        if isinstance(item, LLMResponse):
            return item
        return item(snapshot)
