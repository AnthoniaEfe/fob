"""Least-privilege toolset policies per role."""

from __future__ import annotations

from typing import Final, Literal

from sweagent_lab.agents.types import RoleName
from sweagent_lab.sandbox.protocol import Sandbox
from sweagent_lab.tools.factory import build_default_registry
from sweagent_lab.tools.limits import ToolLimits
from sweagent_lab.tools.registry import ToolRegistry

ToolsetProfile = Literal["default", "least_privilege"]

# Full Phase-1 tool surface (also the single-agent / developer set).
_ALL_TOOLS: Final[frozenset[str]] = frozenset(
    {
        "read_file",
        "edit_file",
        "create_file",
        "list_dir",
        "grep",
        "run_command",
        "run_tests",
        "git_diff",
        "submit",
    }
)

_READ_SEARCH: Final[frozenset[str]] = frozenset(
    {"read_file", "list_dir", "grep", "run_command", "git_diff"}
)

_LEAST_PRIVILEGE: Final[dict[RoleName, frozenset[str]]] = {
    "single": _ALL_TOOLS,
    "planner": frozenset({"read_file", "list_dir", "grep"}),
    "researcher": _READ_SEARCH,
    "developer": _ALL_TOOLS,
    "tester": frozenset(
        {
            "read_file",
            "list_dir",
            "grep",
            "run_command",
            "run_tests",
            "create_file",
            "edit_file",
            "git_diff",
        }
    ),
    "reviewer": _READ_SEARCH,
}


def tools_for_role(
    role: RoleName, *, profile: ToolsetProfile = "least_privilege"
) -> frozenset[str]:
    """Return allowed tool names for ``role`` under ``profile``."""
    if profile == "default":
        return _ALL_TOOLS
    return _LEAST_PRIVILEGE[role]


def path_allowed_for_tester(path: str) -> bool:
    """Return True if a Tester role may create/edit ``path`` (test files only)."""
    normalized = path.replace("\\", "/").lstrip("/")
    name = normalized.rsplit("/", 1)[-1]
    if "/tests/" in f"/{normalized}/" or normalized.startswith("tests/"):
        return True
    if name.startswith("test_") or name.endswith("_test.py"):
        return True
    return False


def build_registry_for_role(
    sandbox: Sandbox,
    role: RoleName,
    *,
    profile: ToolsetProfile = "least_privilege",
    limits: ToolLimits | None = None,
) -> ToolRegistry:
    """Build a registry containing only tools allowed for ``role``."""
    allowed = tools_for_role(role, profile=profile)
    full = build_default_registry(sandbox, limits=limits)
    filtered = ToolRegistry()
    for name in full.names():
        if name in allowed:
            filtered.register(full.get(name))
    return filtered
