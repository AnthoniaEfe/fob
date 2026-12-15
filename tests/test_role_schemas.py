"""P2-M1: handoff and blackboard schema validation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from sweagent_lab.agents.schemas import (
    ContextPackPayload,
    HandoffMessage,
    PlanPayload,
    PlanSubtask,
    ReviewVerdictPayload,
)
from sweagent_lab.orchestration.state import InstanceState


def test_plan_and_handoff_roundtrip() -> None:
    plan = PlanPayload(
        goal="fix bug",
        subtasks=[PlanSubtask(id="1", description="locate")],
    )
    msg = HandoffMessage.from_payload(
        from_role="planner",
        to_role="researcher",
        summary="plan ready",
        payload=plan,
    )
    assert msg.payload_type == "PlanPayload"
    assert msg.payload["goal"] == "fix bug"
    state = InstanceState(instance_id="x")
    state.plan = plan
    state.append_handoff(msg)
    assert len(state.handoffs) == 1
    assert state.plan is not None


def test_invalid_review_decision_rejected() -> None:
    with pytest.raises(ValidationError):
        ReviewVerdictPayload.model_validate({"decision": "maybe", "issues": []})


def test_context_pack_extra_forbidden() -> None:
    with pytest.raises(ValidationError):
        ContextPackPayload.model_validate({"files": [], "extra": 1})
