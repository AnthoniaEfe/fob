"""Orchestrator protocol — LangGraph and custom impls plug in behind this."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from sweagent_lab.data.models import AgentTask
from sweagent_lab.experiments.variant import VariantConfig
from sweagent_lab.orchestration.budget import SharedBudget
from sweagent_lab.orchestration.types import RunResult
from sweagent_lab.sandbox.protocol import Sandbox


@runtime_checkable
class Orchestrator(Protocol):
    """Runs one instance to a patch or budget/error termination."""

    def run(
        self,
        task: AgentTask,
        sandbox: Sandbox,
        budget: SharedBudget,
        config: VariantConfig,
    ) -> RunResult:
        """Execute the orchestrated agent(s) for ``task``."""
