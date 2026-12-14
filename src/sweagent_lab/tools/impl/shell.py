"""Shell command and test-runner tools."""

from __future__ import annotations

from collections.abc import Mapping

from sweagent_lab.tools.base import SandboxTool, schema_object
from sweagent_lab.tools.protocol import ToolResult


def _format_exec_output(stdout: str, stderr: str, exit_code: int, timed_out: bool) -> str:
    parts: list[str] = []
    if timed_out:
        parts.append("timed_out=true")
    parts.append(f"exit_code={exit_code}")
    if stdout:
        parts.append("--- stdout ---")
        parts.append(stdout)
    if stderr:
        parts.append("--- stderr ---")
        parts.append(stderr)
    return "\n".join(parts)


class RunCommandTool(SandboxTool):
    name = "run_command"
    description = "Run a shell command in the workspace with a hard timeout."
    parameters_schema = schema_object(
        {
            "command": {"type": "string"},
            "timeout": {
                "type": "number",
                "description": "Timeout in seconds (optional).",
            },
        },
        required=["command"],
    )

    def _run(self, arguments: Mapping[str, object]) -> ToolResult:
        command = self._require_str(arguments, "command")
        timeout = self._optional_float(arguments, "timeout", self._limits.default_timeout_seconds)
        result = self._sandbox.exec(command, timeout=timeout)
        output = _format_exec_output(
            result.stdout, result.stderr, result.exit_code, result.timed_out
        )
        if result.timed_out:
            return self._finish(ok=False, output=output, error="command timed out")
        if result.exit_code != 0:
            return self._finish(
                ok=False,
                output=output,
                error=f"command failed with exit_code={result.exit_code}",
            )
        return self._finish(ok=True, output=output)


class RunTestsTool(SandboxTool):
    """Run tests via an agent-supplied command.

    Does not consult FAIL_TO_PASS, PASS_TO_PASS, gold patches, or hints.
    The agent must pass the exact shell command to execute (e.g. pytest paths
    it discovered or wrote itself).
    """

    name = "run_tests"
    description = (
        "Run a test command the agent chooses (for example pytest on files it "
        "found or wrote). Does not use hidden gold test lists."
    )
    parameters_schema = schema_object(
        {
            "command": {"type": "string"},
            "timeout": {
                "type": "number",
                "description": "Timeout in seconds (optional).",
            },
        },
        required=["command"],
    )

    def _run(self, arguments: Mapping[str, object]) -> ToolResult:
        command = self._require_str(arguments, "command")
        timeout = self._optional_float(arguments, "timeout", self._limits.run_tests_timeout_seconds)
        result = self._sandbox.exec(command, timeout=timeout)
        output = _format_exec_output(
            result.stdout, result.stderr, result.exit_code, result.timed_out
        )
        if result.timed_out:
            return self._finish(ok=False, output=output, error="run_tests timed out")
        if result.exit_code != 0:
            return self._finish(
                ok=False,
                output=output,
                error=f"tests failed with exit_code={result.exit_code}",
            )
        return self._finish(ok=True, output=output)
