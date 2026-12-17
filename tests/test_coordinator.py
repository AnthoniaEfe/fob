"""P2-M2: deterministic Coordinator routing (zero LLM)."""

from __future__ import annotations

from sweagent_lab.agents.schemas import (
    ReviewVerdictPayload,
)
from sweagent_lab.agents.schemas import (
    TestReportPayload as ReportPayload,
)
from sweagent_lab.experiments.variant import multi3_variant, multi5_variant
from sweagent_lab.orchestration.langgraph_impl.coordinator import (
    entry_role,
    next_after_planner,
    next_after_reviewer,
    next_after_tester,
    roles_for_topology,
)
from sweagent_lab.orchestration.state import InstanceState


def test_roles_for_topology() -> None:
    assert roles_for_topology("multi3") == ["planner", "developer", "tester"]
    assert roles_for_topology("multi5") == [
        "planner",
        "researcher",
        "developer",
        "tester",
        "reviewer",
    ]
    assert roles_for_topology("single") == ["single"]


def test_next_after_planner_skips_researcher_on_multi3() -> None:
    assert next_after_planner(multi3_variant()) == "developer"
    assert next_after_planner(multi5_variant()) == "researcher"


def test_test_fail_loops_then_caps() -> None:
    cfg = multi5_variant()
    # Override caps via model_copy
    cfg = cfg.model_copy(update={"max_dev_test_iters": 2})
    state = InstanceState(instance_id="i")
    state.test_report = ReportPayload(passed=False, summary="f", failing_tests=["t"])
    assert next_after_tester(state, cfg) == "developer"
    assert state.dev_test_iters == 1
    assert next_after_tester(state, cfg) == "developer"
    assert state.dev_test_iters == 2
    assert next_after_tester(state, cfg) == "finalize"
    assert state.last_loop_exit_reason == "dev_test_cap"


def test_test_pass_routes_to_reviewer_or_finalize() -> None:
    state = InstanceState(instance_id="i")
    state.test_report = ReportPayload(passed=True, summary="ok", failing_tests=[])
    assert next_after_tester(state, multi5_variant()) == "reviewer"
    state2 = InstanceState(instance_id="i")
    state2.test_report = ReportPayload(passed=True, summary="ok", failing_tests=[])
    assert next_after_tester(state2, multi3_variant()) == "finalize"
    assert state2.last_loop_exit_reason == "success"


def test_review_reject_loops_then_caps() -> None:
    cfg = multi5_variant().model_copy(update={"max_review_rounds": 1})
    state = InstanceState(instance_id="i")
    state.review_verdict = ReviewVerdictPayload(decision="reject", summary="no")
    assert next_after_reviewer(state, cfg) == "developer"
    assert state.review_rounds == 1
    assert next_after_reviewer(state, cfg) == "finalize"
    assert state.last_loop_exit_reason == "review_cap"


def test_review_approve_finalizes() -> None:
    state = InstanceState(instance_id="i")
    state.review_verdict = ReviewVerdictPayload(decision="approve", summary="ok")
    assert next_after_reviewer(state, multi5_variant()) == "finalize"
    assert state.last_loop_exit_reason == "success"


def test_entry_role() -> None:
    assert entry_role(multi3_variant()) == "planner"
    assert entry_role(multi5_variant()) == "planner"
