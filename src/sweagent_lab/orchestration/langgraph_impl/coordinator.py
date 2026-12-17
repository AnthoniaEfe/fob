"""Deterministic Coordinator: conditional edges on typed state (zero LLM calls)."""

from __future__ import annotations

from typing import Literal

from sweagent_lab.agents.types import RoleName
from sweagent_lab.experiments.variant import TopologyName, VariantConfig
from sweagent_lab.orchestration.state import InstanceState

AfterTester = Literal["developer", "reviewer", "finalize"]
AfterReviewer = Literal["developer", "finalize"]


def roles_for_topology(topology: TopologyName) -> list[RoleName]:
    """Return the ordered active roles for a topology (skip/merge rules)."""
    if topology == "single":
        return ["single"]
    if topology == "multi3":
        # Skip Researcher and Reviewer (approved P2-M2 assumption).
        return ["planner", "developer", "tester"]
    if topology == "multi5":
        return ["planner", "researcher", "developer", "tester", "reviewer"]
    raise ValueError(f"unknown topology: {topology!r}")


def has_researcher(config: VariantConfig) -> bool:
    return "researcher" in roles_for_topology(config.topology)


def has_reviewer(config: VariantConfig) -> bool:
    return "reviewer" in roles_for_topology(config.topology)


def next_after_planner(config: VariantConfig) -> Literal["researcher", "developer"]:
    """Route after Planner: Researcher if present, else Developer (multi3)."""
    if has_researcher(config):
        return "researcher"
    return "developer"


def next_after_tester(state: InstanceState, config: VariantConfig) -> AfterTester:
    """Route after Tester: re-dev on fail (capped), else reviewer or finalize."""
    report = state.test_report
    passed = report is not None and report.passed
    if not passed:
        if state.dev_test_iters >= config.max_dev_test_iters:
            state.last_loop_exit_reason = "dev_test_cap"
            return "finalize"
        state.dev_test_iters += 1
        return "developer"
    if has_reviewer(config):
        return "reviewer"
    state.last_loop_exit_reason = "success"
    return "finalize"


def next_after_reviewer(state: InstanceState, config: VariantConfig) -> AfterReviewer:
    """Route after Reviewer: re-dev on reject (capped), else finalize."""
    verdict = state.review_verdict
    approved = verdict is not None and verdict.decision == "approve"
    if not approved:
        if state.review_rounds >= config.max_review_rounds:
            state.last_loop_exit_reason = "review_cap"
            return "finalize"
        state.review_rounds += 1
        return "developer"
    state.last_loop_exit_reason = "success"
    return "finalize"


def entry_role(config: VariantConfig) -> RoleName:
    """First node for the topology."""
    roles = roles_for_topology(config.topology)
    if not roles or roles == ["single"]:
        raise ValueError("LangGraph coordinator does not run topology=single")
    return roles[0]
