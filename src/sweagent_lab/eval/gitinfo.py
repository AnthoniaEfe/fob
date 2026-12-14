"""Best-effort git SHA for run metadata (outside the config hash)."""

from __future__ import annotations

import subprocess
from pathlib import Path


def current_git_sha(*, cwd: Path | None = None) -> str | None:
    """Return HEAD SHA, or None if not in a git repo / git unavailable."""
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    if completed.returncode != 0:
        return None
    sha = completed.stdout.strip()
    return sha or None
