"""Shared helpers for sandbox-backed tools."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from sweagent_lab.sandbox.protocol import Sandbox
from sweagent_lab.tools.limits import ToolLimits, truncate_output
from sweagent_lab.tools.protocol import ToolResult


class SandboxTool:
    """Base class for tools that share a sandbox and limits."""

    name: ClassVar[str] = ""
    description: ClassVar[str] = ""
    parameters_schema: ClassVar[dict[str, object]] = {}

    def __init__(self, sandbox: Sandbox, limits: ToolLimits) -> None:
        self._sandbox = sandbox
        self._limits = limits

    def run(self, arguments: Mapping[str, object]) -> ToolResult:
        try:
            return self._run(arguments)
        except Exception as exc:
            return ToolResult(ok=False, output="", error=str(exc), truncated=False)

    def _run(self, arguments: Mapping[str, object]) -> ToolResult:
        raise NotImplementedError

    def _require_str(self, arguments: Mapping[str, object], key: str) -> str:
        if key not in arguments:
            raise ValueError(f"missing required argument: {key}")
        value = arguments[key]
        if not isinstance(value, str):
            raise ValueError(f"argument {key!r} must be a string")
        return value

    def _optional_str(
        self,
        arguments: Mapping[str, object],
        key: str,
        default: str,
    ) -> str:
        if key not in arguments or arguments[key] is None:
            return default
        value = arguments[key]
        if not isinstance(value, str):
            raise ValueError(f"argument {key!r} must be a string")
        return value

    def _optional_float(
        self,
        arguments: Mapping[str, object],
        key: str,
        default: float,
    ) -> float:
        if key not in arguments or arguments[key] is None:
            return default
        value = arguments[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"argument {key!r} must be a number")
        result = float(value)
        if result <= 0:
            raise ValueError(f"argument {key!r} must be positive")
        return result

    def _finish(self, *, ok: bool, output: str = "", error: str | None = None) -> ToolResult:
        text = output if ok or output else (error or "")
        truncated_text, truncated = truncate_output(text, limits=self._limits)
        if ok:
            return ToolResult(ok=True, output=truncated_text, error=None, truncated=truncated)
        # Prefer keeping the error message intact when failing.
        err = error or truncated_text
        err_out, err_truncated = truncate_output(err, limits=self._limits)
        return ToolResult(ok=False, output="", error=err_out, truncated=err_truncated)


def schema_object(
    properties: dict[str, Any],
    required: list[str] | None = None,
) -> dict[str, object]:
    """Build a JSON Schema object for tool parameters."""
    return {
        "type": "object",
        "properties": properties,
        "required": required or [],
        "additionalProperties": False,
    }
