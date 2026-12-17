"""LangGraph StateGraph assembly (langgraph imports confined here)."""

from __future__ import annotations

from collections.abc import Hashable, Mapping
from typing import Any, Literal, TypedDict, cast

from langgraph.graph import END, START, StateGraph

from sweagent_lab.agents.protocol import Role
from sweagent_lab.agents.types import RoleName
from sweagent_lab.config.models import ModelConfig
from sweagent_lab.data.models import AgentTask
from sweagent_lab.experiments.variant import VariantConfig
from sweagent_lab.orchestration.budget import SharedBudget
from sweagent_lab.orchestration.langgraph_impl.coordinator import (
    has_researcher,
    has_reviewer,
)
from sweagent_lab.orchestration.langgraph_impl.nodes import (
    make_finalize_node,
    make_role_node,
)
from sweagent_lab.sandbox.protocol import Sandbox
from sweagent_lab.tracing.protocol import TraceRecorder


class GraphState(TypedDict, total=False):
    """Serializable graph state for checkpointing."""

    blackboard: dict[str, Any]
    termination_reason: str | None
    pending_route: str | None
    llm_calls: int
    total_cost_usd: float
    input_tokens: int
    output_tokens: int
    role_invocations: int
    error: str | None
    last_node: str


def build_multi_agent_graph(
    *,
    roles: Mapping[RoleName, Role],
    config: VariantConfig,
    task: AgentTask,
    sandbox: Sandbox,
    budget: SharedBudget,
    experiment_model: ModelConfig,
    recorder: TraceRecorder | None = None,
    run_instance_id: str | None = None,
) -> StateGraph[GraphState]:
    """Assemble a topology-specific StateGraph (multi3 or multi5)."""
    if config.topology not in {"multi3", "multi5"}:
        raise ValueError(f"graph requires multi3/multi5, got {config.topology!r}")
    if config.routing_mode != "rule":
        raise ValueError(f"only routing_mode=rule supported, got {config.routing_mode!r}")

    def role_node(role: RoleName) -> Any:
        return make_role_node(
            role,
            roles=roles,
            config=config,
            task=task,
            sandbox=sandbox,
            budget=budget,
            experiment_model=experiment_model,
            recorder=recorder,
            run_instance_id=run_instance_id,
        )

    builder: StateGraph[GraphState] = StateGraph(GraphState)
    # LangGraph's NodeInput typing is stricter than our GraphState-returning callables.
    builder.add_node("planner", cast(Any, role_node("planner")))
    builder.add_node("developer", cast(Any, role_node("developer")))
    builder.add_node("tester", cast(Any, role_node("tester")))
    builder.add_node("finalize", cast(Any, make_finalize_node()))
    if has_researcher(config):
        builder.add_node("researcher", cast(Any, role_node("researcher")))
    if has_reviewer(config):
        builder.add_node("reviewer", cast(Any, role_node("reviewer")))

    builder.add_edge(START, "planner")

    def read_route(state: GraphState) -> str:
        if state.get("termination_reason"):
            return "finalize"
        route = state.get("pending_route")
        if not route:
            return "finalize"
        return str(route)

    def route_planner(state: GraphState) -> Literal["researcher", "developer", "finalize"]:
        nxt = read_route(state)
        if nxt == "researcher" and has_researcher(config):
            return "researcher"
        if nxt == "developer":
            return "developer"
        return "finalize"

    planner_map: dict[Hashable, str] = {
        "developer": "developer",
        "finalize": "finalize",
        "researcher": "researcher" if has_researcher(config) else "developer",
    }
    builder.add_conditional_edges("planner", route_planner, planner_map)

    if has_researcher(config):

        def route_researcher(state: GraphState) -> Literal["developer", "finalize"]:
            nxt = read_route(state)
            return "finalize" if nxt == "finalize" else "developer"

        builder.add_conditional_edges(
            "researcher",
            route_researcher,
            {"developer": "developer", "finalize": "finalize"},
        )

    builder.add_edge("developer", "tester")

    def route_tester(
        state: GraphState,
    ) -> Literal["developer", "reviewer", "finalize"]:
        nxt = read_route(state)
        if nxt == "developer":
            return "developer"
        if nxt == "reviewer" and has_reviewer(config):
            return "reviewer"
        return "finalize"

    tester_map: dict[Hashable, str] = {
        "developer": "developer",
        "finalize": "finalize",
        "reviewer": "reviewer" if has_reviewer(config) else "finalize",
    }
    builder.add_conditional_edges("tester", route_tester, tester_map)

    if has_reviewer(config):

        def route_reviewer(state: GraphState) -> Literal["developer", "finalize"]:
            nxt = read_route(state)
            return "developer" if nxt == "developer" else "finalize"

        builder.add_conditional_edges(
            "reviewer",
            route_reviewer,
            {"developer": "developer", "finalize": "finalize"},
        )

    builder.add_edge("finalize", END)
    return builder


def compile_multi_agent_graph(
    builder: StateGraph[GraphState],
    *,
    checkpointer: Any | None = None,
    interrupt_after: list[str] | None = None,
) -> Any:
    """Compile ``builder`` with optional checkpointer / interrupt points."""
    kwargs: dict[str, Any] = {}
    if checkpointer is not None:
        kwargs["checkpointer"] = checkpointer
    if interrupt_after:
        kwargs["interrupt_after"] = interrupt_after
    return builder.compile(**kwargs)
