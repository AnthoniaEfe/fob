"""Git diff and submit tools."""

from __future__ import annotations

from collections.abc import Mapping

from sweagent_lab.tools.base import SandboxTool, schema_object
from sweagent_lab.tools.protocol import ToolResult


class GitDiffTool(SandboxTool):
    name = "git_diff"
    description = "Return the unified diff of workspace changes against HEAD."
    parameters_schema = schema_object({}, required=[])

    def _run(self, arguments: Mapping[str, object]) -> ToolResult:
        del arguments  # no parameters
        diff = self._sandbox.get_diff()
        return self._finish(ok=True, output=diff)


class SubmitTool(SandboxTool):
    name = "submit"
    description = (
        "Signal that the agent is done. Returns the current git diff. "
        "The agent loop (M5) should stop after this tool."
    )
    parameters_schema = schema_object({}, required=[])

    def _run(self, arguments: Mapping[str, object]) -> ToolResult:
        del arguments
        diff = self._sandbox.get_diff()
        header = "submitted=true\n"
        return self._finish(ok=True, output=header + diff)
