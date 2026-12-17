"""LangGraphOrchestrator — multi-agent path behind the Orchestrator Protocol."""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any

from sweagent_lab.agent.types import TerminationReason
from sweagent_lab.agents.protocol import Role
from sweagent_lab.agents.types import RoleName
from sweagent_lab.config.models import ModelConfig
from sweagent_lab.data.models import AgentTask
from sweagent_lab.experiments.variant import VariantConfig
from sweagent_lab.orchestration.budget import SharedBudget
from sweagent_lab.orchestration.langgraph_impl.graph import (
    build_multi_agent_graph,
    compile_multi_agent_graph,
)
from sweagent_lab.orchestration.state import InstanceState
from sweagent_lab.orchestration.types import RunResult
from sweagent_lab.sandbox.protocol import Sandbox
from sweagent_lab.tracing.protocol import TraceRecorder

_TERMINATION_VALUES: frozenset[str] = frozenset(
    {
        "submit",
        "max_steps",
        "max_cost",
        "max_wall_time",
        "malformed_tool_calls",
        "error",
        "dev_test_cap",
        "review_cap",
    }
)


def _as_termination(value: str | None) -> TerminationReason:
    if value is None:
        return "error"
    if value in _TERMINATION_VALUES:
        return value  # type: ignore[return-value]
    return "error"


class LangGraphOrchestrator:
    """Runs multi3/multi5 topologies via LangGraph + deterministic Coordinator.

    Resume: construct with the same ``checkpointer`` and ``thread_id``; call
    ``run`` again (or ``resume``) after an interrupt. ``Orchestrator.run``
    signature is unchanged for Protocol compatibility.
    """

    def __init__(
        self,
        *,
        roles: Mapping[RoleName, Role],
        experiment_model: ModelConfig,
        checkpointer: Any | None = None,
        thread_id: str | None = None,
        recorder: TraceRecorder | None = None,
        run_instance_id: str | None = None,
        interrupt_after: list[str] | None = None,
    ) -> None:
        self._roles = dict(roles)
        self._experiment_model = experiment_model
        self._checkpointer = checkpointer
        self._thread_id = thread_id
        self._recorder = recorder
        self._run_instance_id = run_instance_id
        self._interrupt_after = interrupt_after

    def run(
        self,
        task: AgentTask,
        sandbox: Sandbox,
        budget: SharedBudget,
        config: VariantConfig,
    ) -> RunResult:
        if config.topology not in {"multi3", "multi5"}:
            raise ValueError(
                f"LangGraphOrchestrator requires topology multi3/multi5, got {config.topology!r}"
            )
        self._validate_roles(config)
        started = time.monotonic()
        board = InstanceState(instance_id=task.instance_id)
        initial: dict[str, Any] = {
            "blackboard": board.model_dump(mode="json"),
            "termination_reason": None,
            "pending_route": None,
            "llm_calls": 0,
            "total_cost_usd": 0.0,
            "input_tokens": 0,
            "output_tokens": 0,
            "role_invocations": 0,
            "error": None,
            "last_node": "",
        }
        builder = build_multi_agent_graph(
            roles=self._roles,
            config=config,
            task=task,
            sandbox=sandbox,
            budget=budget,
            experiment_model=self._experiment_model,
            recorder=self._recorder,
            run_instance_id=self._run_instance_id,
        )
        compiled = compile_multi_agent_graph(
            builder,
            checkpointer=self._checkpointer,
            interrupt_after=self._interrupt_after,
        )
        invoke_cfg = self._invoke_config()
        if invoke_cfg is None:
            final = compiled.invoke(initial)
            interrupted = False
        else:
            final = compiled.invoke(initial, invoke_cfg)
            snap = compiled.get_state(invoke_cfg)
            interrupted = bool(snap.next)
        wall = time.monotonic() - started
        return self._to_result(
            task.instance_id,
            final,
            wall_seconds=wall,
            budget=budget,
            interrupted=interrupted,
        )

    def resume(
        self,
        task: AgentTask,
        sandbox: Sandbox,
        budget: SharedBudget,
        config: VariantConfig,
    ) -> RunResult:
        """Continue a previously interrupted run (same checkpointer + thread_id)."""
        if self._checkpointer is None or self._thread_id is None:
            raise ValueError("resume requires checkpointer and thread_id")
        self._validate_roles(config)
        started = time.monotonic()
        builder = build_multi_agent_graph(
            roles=self._roles,
            config=config,
            task=task,
            sandbox=sandbox,
            budget=budget,
            experiment_model=self._experiment_model,
            recorder=self._recorder,
            run_instance_id=self._run_instance_id,
        )
        # Resume without interrupt unless caller still wants one.
        compiled = compile_multi_agent_graph(
            builder,
            checkpointer=self._checkpointer,
            interrupt_after=self._interrupt_after,
        )
        invoke_cfg = self._invoke_config()
        assert invoke_cfg is not None
        final = compiled.invoke(None, invoke_cfg)
        snap = compiled.get_state(invoke_cfg)
        interrupted = bool(snap.next)
        wall = time.monotonic() - started
        return self._to_result(
            task.instance_id,
            final,
            wall_seconds=wall,
            budget=budget,
            interrupted=interrupted,
        )

    def _invoke_config(self) -> dict[str, Any] | None:
        if self._checkpointer is None:
            return None
        thread = self._thread_id or self._run_instance_id or "default"
        return {"configurable": {"thread_id": thread}}

    def _validate_roles(self, config: VariantConfig) -> None:
        from sweagent_lab.orchestration.langgraph_impl.coordinator import roles_for_topology

        needed = roles_for_topology(config.topology)
        missing = [r for r in needed if r not in self._roles]
        if missing:
            raise ValueError(f"missing roles for topology {config.topology!r}: {missing}")

    def _to_result(
        self,
        instance_id: str,
        final: dict[str, Any],
        *,
        wall_seconds: float,
        budget: SharedBudget,
        interrupted: bool = False,
    ) -> RunResult:
        board = InstanceState.model_validate(final.get("blackboard") or {})
        raw_term = final.get("termination_reason")
        term = _as_termination(raw_term if isinstance(raw_term, str) else None)
        if interrupted and raw_term is None:
            term = "error"
        # Prefer shared-budget reason if ledger refused mid-run.
        exhausted = budget.exhausted_reason()
        if exhausted is not None and term in {"submit", "error"} and not interrupted:
            term = _as_termination(exhausted)
        patch = board.patch or ""
        last_node = str(final.get("last_node") or "finalize")
        role = last_node if last_node in self._roles else "developer"
        llm_calls = int(final.get("llm_calls") or 0)
        steps = int(final.get("role_invocations") or llm_calls)
        cost = float(final.get("total_cost_usd") or 0.0)
        # Sync wall onto shared budget for observers.
        budget.wall_seconds_used = max(budget.wall_seconds_used, wall_seconds)
        err = final.get("error") if isinstance(final.get("error"), str) else None
        if interrupted and err is None:
            err = "interrupted"
        return RunResult(
            instance_id=instance_id,
            termination_reason=term,
            patch=patch,
            steps=steps,
            llm_calls=llm_calls,
            total_cost_usd=cost,
            wall_seconds=wall_seconds,
            trace=[],
            error=err,
            agent_role=role,
            graph_node=last_node,
            meta={
                "dev_test_iters": str(board.dev_test_iters),
                "review_rounds": str(board.review_rounds),
                "last_loop_exit_reason": board.last_loop_exit_reason or "",
                "interrupted": "1" if interrupted else "0",
            },
        )
