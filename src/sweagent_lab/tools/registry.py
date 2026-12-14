"""Named registry of tools and OpenAI-style schemas."""

from __future__ import annotations

from collections.abc import Iterable

from sweagent_lab.tools.protocol import Tool, ToolResult


class ToolRegistry:
    """Lookup table for tools exposed to the agent / LLM."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        """Register ``tool``. Raises if the name is already taken."""
        if tool.name in self._tools:
            raise ValueError(f"tool already registered: {tool.name}")
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool:
        """Return a tool by name."""
        try:
            return self._tools[name]
        except KeyError as exc:
            raise KeyError(f"unknown tool: {name}") from exc

    def names(self) -> list[str]:
        """Return registered tool names in registration order."""
        return list(self._tools)

    def run(self, name: str, arguments: dict[str, object]) -> ToolResult:
        """Dispatch to a tool by name."""
        return self.get(name).run(arguments)

    def list_schemas(self) -> list[dict[str, object]]:
        """Return OpenAI function-calling schemas for all tools."""
        schemas: list[dict[str, object]] = []
        for tool in self._tools.values():
            schemas.append(
                {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.parameters_schema,
                    },
                }
            )
        return schemas

    def __iter__(self) -> Iterable[Tool]:
        return iter(self._tools.values())
