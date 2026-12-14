"""Agent protocol."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from sweagent_lab.agent.types import AgentResult
from sweagent_lab.data.models import AgentTask


@runtime_checkable
class Agent(Protocol):
    """Runs one agent task to a patch or budget termination."""

    def run(self, task: AgentTask) -> AgentResult:
        """Execute the agent loop for ``task``."""
