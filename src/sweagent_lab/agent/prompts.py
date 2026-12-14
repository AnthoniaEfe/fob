"""Load versioned agent system prompts."""

from __future__ import annotations

from functools import lru_cache
from importlib import resources
from pathlib import Path


def prompt_path(version: str) -> Path:
    """Resolve ``prompts/<version>.md`` from the repo root or package data."""
    # Prefer repo-root prompts/ during development.
    repo_root = Path(__file__).resolve().parents[3]
    candidate = repo_root / "prompts" / f"{version}.md"
    if candidate.is_file():
        return candidate
    # Fallback: packaged data if ever installed as a wheel with prompts included.
    try:
        root = resources.files("sweagent_lab")
        packaged = Path(str(root)) / "prompts" / f"{version}.md"
        if packaged.is_file():
            return packaged
    except (TypeError, FileNotFoundError, ModuleNotFoundError):
        pass
    raise FileNotFoundError(f"prompt not found for version {version!r}: {candidate}")


@lru_cache(maxsize=8)
def load_system_prompt(version: str) -> str:
    """Load and cache the system prompt text for ``version`` (e.g. ``react_v1``)."""
    return prompt_path(version).read_text(encoding="utf-8")
