"""Workspace-relative path validation."""

from __future__ import annotations

from pathlib import PurePosixPath

from sweagent_lab.sandbox.protocol import SandboxPathError


def resolve_workspace_path(path: str, *, workspace: str = "/testbed") -> str:
    """Resolve ``path`` under ``workspace`` and reject escapes.

    Absolute paths are allowed only when they stay under ``workspace``.
    """
    root = PurePosixPath(workspace)
    raw = PurePosixPath(path)
    candidate = raw if raw.is_absolute() else root / raw
    normalized = PurePosixPath(candidate.as_posix())
    try:
        relative = normalized.relative_to(root)
    except ValueError as exc:
        raise SandboxPathError(f"path escapes workspace {workspace}: {path}") from exc
    if ".." in relative.parts:
        raise SandboxPathError(f"path escapes workspace {workspace}: {path}")
    return (root / relative).as_posix()
