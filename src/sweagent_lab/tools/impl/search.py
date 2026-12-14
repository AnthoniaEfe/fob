"""Grep / search tool."""

from __future__ import annotations

import shlex
from collections.abc import Mapping

from sweagent_lab.tools.base import SandboxTool, schema_object
from sweagent_lab.tools.protocol import ToolResult


class GrepTool(SandboxTool):
    name = "grep"
    description = (
        "Search for a regex/text pattern under a workspace path. "
        "Uses ripgrep when available, otherwise grep -RIn."
    )
    parameters_schema = schema_object(
        {
            "pattern": {"type": "string"},
            "path": {"type": "string", "description": "File or directory (default: .)."},
        },
        required=["pattern"],
    )

    def _run(self, arguments: Mapping[str, object]) -> ToolResult:
        pattern = self._require_str(arguments, "pattern")
        path = self._optional_str(arguments, "path", ".")
        timeout = self._limits.default_timeout_seconds
        rg_cmd = (
            f"rg --line-number --hidden --no-heading --color never -- "
            f"{shlex.quote(pattern)} {shlex.quote(path)}"
        )
        result = self._sandbox.exec(rg_cmd, timeout=timeout)
        if result.exit_code == 127 or "command not found" in result.stderr.lower():
            grep_cmd = f"grep -RIn -- {shlex.quote(pattern)} {shlex.quote(path)} || true"
            result = self._sandbox.exec(grep_cmd, timeout=timeout)
        if result.timed_out:
            return self._finish(ok=False, error="grep timed out")
        # rg: 0 = matches, 1 = no matches, >=2 = error.
        if result.exit_code >= 2:
            err = result.stderr.strip() or f"exit {result.exit_code}"
            return self._finish(ok=False, error=f"grep failed: {err}")
        return self._finish(ok=True, output=result.stdout)
