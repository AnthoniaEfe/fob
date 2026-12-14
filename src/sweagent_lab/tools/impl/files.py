"""File read / edit / create / list tools."""

from __future__ import annotations

from collections.abc import Mapping

from sweagent_lab.tools.base import SandboxTool, schema_object
from sweagent_lab.tools.protocol import ToolResult


class ReadFileTool(SandboxTool):
    name = "read_file"
    description = "Read a UTF-8 text file from the workspace."
    parameters_schema = schema_object(
        {"path": {"type": "string", "description": "Path relative to the workspace root."}},
        required=["path"],
    )

    def _run(self, arguments: Mapping[str, object]) -> ToolResult:
        path = self._require_str(arguments, "path")
        try:
            data = self._sandbox.read_file(path)
        except FileNotFoundError:
            return self._finish(ok=False, error=f"file not found: {path}")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            return self._finish(ok=False, error=f"file is not valid UTF-8: {path}")
        return self._finish(ok=True, output=text)


class EditFileTool(SandboxTool):
    name = "edit_file"
    description = (
        "Replace exactly one occurrence of old_str with new_str in a file. "
        "Fails if the string is missing or appears more than once."
    )
    parameters_schema = schema_object(
        {
            "path": {"type": "string"},
            "old_str": {"type": "string"},
            "new_str": {"type": "string"},
        },
        required=["path", "old_str", "new_str"],
    )

    def _run(self, arguments: Mapping[str, object]) -> ToolResult:
        path = self._require_str(arguments, "path")
        old_str = self._require_str(arguments, "old_str")
        new_str = self._require_str(arguments, "new_str")
        if old_str == "":
            return self._finish(ok=False, error="old_str must not be empty")
        try:
            data = self._sandbox.read_file(path)
        except FileNotFoundError:
            return self._finish(ok=False, error=f"file not found: {path}")
        text = data.decode("utf-8")
        count = text.count(old_str)
        if count == 0:
            return self._finish(
                ok=False,
                error=f"edit_file failed: old_str not found in {path} (matches=0)",
            )
        if count > 1:
            return self._finish(
                ok=False,
                error=(
                    f"edit_file failed: old_str is ambiguous in {path} "
                    f"(matches={count}); provide a unique string"
                ),
            )
        updated = text.replace(old_str, new_str, 1)
        self._sandbox.write_file(path, updated)
        return self._finish(ok=True, output=f"updated {path}")


class CreateFileTool(SandboxTool):
    name = "create_file"
    description = "Create a new UTF-8 text file. Fails if the path already exists."
    parameters_schema = schema_object(
        {
            "path": {"type": "string"},
            "content": {"type": "string"},
        },
        required=["path", "content"],
    )

    def _run(self, arguments: Mapping[str, object]) -> ToolResult:
        path = self._require_str(arguments, "path")
        content = self._require_str(arguments, "content")
        try:
            self._sandbox.read_file(path)
        except FileNotFoundError:
            self._sandbox.write_file(path, content)
            return self._finish(ok=True, output=f"created {path}")
        return self._finish(ok=False, error=f"file already exists: {path}")


class ListDirTool(SandboxTool):
    name = "list_dir"
    description = "List entries in a workspace directory."
    parameters_schema = schema_object(
        {"path": {"type": "string", "description": "Directory path (default: .)."}},
        required=[],
    )

    def _run(self, arguments: Mapping[str, object]) -> ToolResult:
        path = self._optional_str(arguments, "path", ".")
        # Use ls via exec so FakeSandbox and DockerSandbox both work.
        timeout = self._limits.default_timeout_seconds
        result = self._sandbox.exec(["ls", "-la", "--", path], timeout=timeout)
        if result.timed_out:
            return self._finish(ok=False, error=f"list_dir timed out for {path}")
        if result.exit_code != 0:
            err = result.stderr.strip() or result.stdout.strip() or f"exit {result.exit_code}"
            return self._finish(ok=False, error=f"list_dir failed for {path}: {err}")
        return self._finish(ok=True, output=result.stdout)
