"""Role and finalize node factories (langgraph-free; used by graph.py)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from sweagent_lab.agents.protocol import Role, RoleContext
from sweagent_lab.agents.routing import resolve_role_model
from sweagent_lab.agents.toolsets import build_registry_for_role
from sweagent_lab.agents.types import RoleName
from sweagent_lab.config.models import ModelConfig
from sweagent_lab.data.models import AgentTask
from sweagent_lab.experiments.variant import VariantConfig
from sweagent_lab.llm.budgeted import BudgetExhaustedError
from sweagent_lab.orchestration.budget import SharedBudget
from sweagent_lab.orchestration.langgraph_impl.coordinator import (
    next_after_planner,
    next_after_reviewer,
    next_after_tester,
)
from sweagent_lab.orchestration.state import InstanceState
from sweagent_lab.sandbox.protocol import Sandbox
from sweagent_lab.tracing.protocol import TraceRecorder

GraphState = dict[str, Any]
RoleNode = Callable[[GraphState], GraphState]


def blackboard_from_state(state: GraphState) -> InstanceState:
    return InstanceState.model_validate(state["blackboard"])


def write_blackboard(state: GraphState, board: InstanceState) -> GraphState:
    out = dict(state)
    out["blackboard"] = board.model_dump(mode="json")
    return out


def make_role_node(
    role: RoleName,
    *,
    roles: Mapping[RoleName, Role],
    config: VariantConfig,
    task: AgentTask,
    sandbox: Sandbox,
    budget: SharedBudget,
    experiment_model: ModelConfig,
    recorder: TraceRecorder | None = None,
    run_instance_id: str | None = None,
) -> RoleNode:
    """Build a node that runs ``role`` once and updates graph counters."""

    def node(state: GraphState) -> GraphState:
        if state.get("termination_reason"):
            return state
        board = blackboard_from_state(state)
        agent = roles[role]
        tools = build_registry_for_role(sandbox, role, profile=config.toolset_profile)
        model = resolve_role_model(config, role, experiment_model)
        ctx = RoleContext(
            task=task,
            state=board,
            tools=tools,
            budget=budget,
            model=model,
            agent_role=role,
            graph_node=role,
            recorder=recorder,
            run_instance_id=run_instance_id,
        )
        try:
            outcome = agent.run(ctx)
        except BudgetExhaustedError as exc:
            out = write_blackboard(state, board)
            out["termination_reason"] = exc.reason
            out["error"] = str(exc)
            out["last_node"] = role
            out["pending_route"] = "finalize"
            out["role_invocations"] = int(state.get("role_invocations") or 0) + 1
            return out

        out = write_blackboard(state, board)
        out["last_node"] = role
        out["role_invocations"] = int(state.get("role_invocations") or 0) + 1
        out["llm_calls"] = int(state.get("llm_calls") or 0) + outcome.llm_calls
        out["total_cost_usd"] = float(state.get("total_cost_usd") or 0.0) + outcome.cost_usd
        out["input_tokens"] = int(state.get("input_tokens") or 0) + outcome.input_tokens
        out["output_tokens"] = int(state.get("output_tokens") or 0) + outcome.output_tokens
        if outcome.termination_reason:
            out["termination_reason"] = outcome.termination_reason
            out["pending_route"] = "finalize"
            return out
        reason = budget.exhausted_reason()
        if reason is not None:
            out["termination_reason"] = reason
            out["pending_route"] = "finalize"
            return out

        # Coordinator routing (deterministic; mutates board counters in place).
        if role == "planner":
            out["pending_route"] = next_after_planner(config)
        elif role == "researcher":
            out["pending_route"] = "developer"
        elif role == "developer":
            out["pending_route"] = "tester"
        elif role == "tester":
            route = next_after_tester(board, config)
            out = write_blackboard(out, board)
            out["pending_route"] = route
        elif role == "reviewer":
            route = next_after_reviewer(board, config)
            out = write_blackboard(out, board)
            out["pending_route"] = route
        else:
            out["pending_route"] = "finalize"
        return out

    return node


def make_finalize_node() -> RoleNode:
    def node(state: GraphState) -> GraphState:
        board = blackboard_from_state(state)
        term = state.get("termination_reason")
        if term is None:
            if board.last_loop_exit_reason == "dev_test_cap":
                term = "dev_test_cap"
            elif board.last_loop_exit_reason == "review_cap":
                term = "review_cap"
            else:
                term = "submit"
        out = write_blackboard(state, board)
        out["termination_reason"] = term
        out["last_node"] = "finalize"
        out["pending_route"] = None
        return out

    return node
