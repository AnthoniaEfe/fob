"""Role Protocol — implemented by P2-M5 role agents; stubs used in M1 tests."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from sweagent_lab.agents.schemas import HandoffMessage
from sweagent_lab.agents.types import RoleName
from sweagent_lab.config.models import ModelConfig
from sweagent_lab.data.models import AgentTask
from sweagent_lab.orchestration.budget import SharedBudget
from sweagent_lab.orchestration.state import InstanceState
from sweagent_lab.tools.registry import ToolRegistry
from sweagent_lab.tracing.protocol import TraceRecorder


class RoleContext(BaseModel):
    """Inputs available to one role invocation."""

    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

    task: AgentTask
    state: InstanceState
    tools: ToolRegistry
    budget: SharedBudget
    model: ModelConfig
    agent_role: RoleName
    graph_node: str
    recorder: TraceRecorder | None = None
    run_instance_id: str | None = None


class RoleOutcome(BaseModel):
    """Result of one role invocation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    handoff: HandoffMessage | None = None
    termination_reason: str | None = None
    llm_calls: int = 0
    cost_usd: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    meta: dict[str, str] = Field(default_factory=dict)


@runtime_checkable
class Role(Protocol):
    """One specialized agent role."""

    @property
    def name(self) -> RoleName:
        """Stable role identifier."""

    def run(self, ctx: RoleContext) -> RoleOutcome:
        """Execute the role once against ``ctx``."""
