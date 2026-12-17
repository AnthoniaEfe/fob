"""Typed per-instance blackboard for multi-agent orchestration."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from sweagent_lab.agents.schemas import (
    ContextPackPayload,
    HandoffMessage,
    PlanPayload,
    ReviewVerdictPayload,
    TestReportPayload,
)


class InstanceState(BaseModel):
    """Shared typed state / blackboard for one instance run.

    Role-specific slots stay ``None`` until a role writes them.
    Handoffs are append-only structured summaries.
    Loop counters drive the deterministic Coordinator (P2-M2).
    """

    model_config = ConfigDict(extra="forbid")

    instance_id: str
    plan: PlanPayload | None = None
    context_pack: ContextPackPayload | None = None
    patch: str | None = None
    test_report: TestReportPayload | None = None
    review_verdict: ReviewVerdictPayload | None = None
    handoffs: list[HandoffMessage] = Field(default_factory=list)
    meta: dict[str, str] = Field(default_factory=dict)
    # Coordinator loop counters (P2-M2).
    dev_test_iters: int = 0
    review_rounds: int = 0
    last_loop_exit_reason: str | None = None

    def append_handoff(self, message: HandoffMessage) -> None:
        """Record a structured handoff on the blackboard."""
        self.handoffs.append(message)
