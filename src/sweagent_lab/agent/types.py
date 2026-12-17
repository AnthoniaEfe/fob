"""Agent run results and in-memory step traces."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

TerminationReason = Literal[
    "submit",
    "max_steps",
    "max_cost",
    "max_wall_time",
    "malformed_tool_calls",
    "error",
    "dev_test_cap",
    "review_cap",
]


class AgentStep(BaseModel):
    """One recorded step of the ReAct loop (in-memory until M6)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    step_index: int
    kind: Literal["llm", "tool", "system"]
    detail: dict[str, Any] = Field(default_factory=dict)


class AgentResult(BaseModel):
    """Outcome of running the agent on one task."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    instance_id: str
    termination_reason: TerminationReason
    patch: str
    steps: int
    llm_calls: int
    total_cost_usd: float
    wall_seconds: float
    trace: list[AgentStep] = Field(default_factory=list)
    error: str | None = None
