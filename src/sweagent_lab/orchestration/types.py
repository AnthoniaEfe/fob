"""Orchestrator run results (compatible with Phase 1 AgentResult)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from sweagent_lab.agent.types import AgentResult, AgentStep, TerminationReason

OrchestratorTermination = TerminationReason


class RunResult(BaseModel):
    """Outcome of ``Orchestrator.run`` — field-compatible with ``AgentResult``."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    instance_id: str
    termination_reason: OrchestratorTermination
    patch: str
    steps: int
    llm_calls: int
    total_cost_usd: float
    wall_seconds: float
    trace: list[AgentStep] = Field(default_factory=list)
    error: str | None = None
    agent_role: str = "single"
    graph_node: str = "single_agent"
    meta: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def from_agent_result(
        cls,
        result: AgentResult,
        *,
        agent_role: str = "single",
        graph_node: str = "single_agent",
    ) -> RunResult:
        return cls(
            instance_id=result.instance_id,
            termination_reason=result.termination_reason,
            patch=result.patch,
            steps=result.steps,
            llm_calls=result.llm_calls,
            total_cost_usd=result.total_cost_usd,
            wall_seconds=result.wall_seconds,
            trace=list(result.trace),
            error=result.error,
            agent_role=agent_role,
            graph_node=graph_node,
        )

    def to_agent_result(self) -> AgentResult:
        """Down-convert for Phase 1 finish/eval helpers."""
        return AgentResult(
            instance_id=self.instance_id,
            termination_reason=self.termination_reason,
            patch=self.patch,
            steps=self.steps,
            llm_calls=self.llm_calls,
            total_cost_usd=self.total_cost_usd,
            wall_seconds=self.wall_seconds,
            trace=list(self.trace),
            error=self.error,
        )
