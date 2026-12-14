"""Build the default tool registry for a sandbox."""

from __future__ import annotations

from sweagent_lab.sandbox.protocol import Sandbox
from sweagent_lab.tools.impl.files import CreateFileTool, EditFileTool, ListDirTool, ReadFileTool
from sweagent_lab.tools.impl.git_tools import GitDiffTool, SubmitTool
from sweagent_lab.tools.impl.search import GrepTool
from sweagent_lab.tools.impl.shell import RunCommandTool, RunTestsTool
from sweagent_lab.tools.limits import ToolLimits
from sweagent_lab.tools.registry import ToolRegistry


def build_default_registry(
    sandbox: Sandbox,
    limits: ToolLimits | None = None,
) -> ToolRegistry:
    """Register the nine Phase-1 tools against ``sandbox``."""
    resolved = limits or ToolLimits()
    registry = ToolRegistry()
    for tool in (
        ReadFileTool(sandbox, resolved),
        EditFileTool(sandbox, resolved),
        CreateFileTool(sandbox, resolved),
        ListDirTool(sandbox, resolved),
        GrepTool(sandbox, resolved),
        RunCommandTool(sandbox, resolved),
        RunTestsTool(sandbox, resolved),
        GitDiffTool(sandbox, resolved),
        SubmitTool(sandbox, resolved),
    ):
        registry.register(tool)
    return registry
