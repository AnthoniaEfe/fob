"""Agent role names for multi-agent orchestration."""

from __future__ import annotations

from typing import Final, Literal

RoleName = Literal[
    "single",
    "planner",
    "researcher",
    "developer",
    "tester",
    "reviewer",
]

ALL_ROLE_NAMES: Final[tuple[RoleName, ...]] = (
    "single",
    "planner",
    "researcher",
    "developer",
    "tester",
    "reviewer",
)

MULTI_AGENT_ROLES: Final[tuple[RoleName, ...]] = (
    "planner",
    "researcher",
    "developer",
    "tester",
    "reviewer",
)
