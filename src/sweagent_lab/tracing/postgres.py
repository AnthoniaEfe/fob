"""Postgres (SQLAlchemy) TraceRecorder implementation."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from sweagent_lab.db.models import EvalResult, LLMCall, Run, RunInstance, Step, ToolCall
from sweagent_lab.llm.types import ChatMessage, TokenUsage
from sweagent_lab.tracing.protocol import (
    DEFAULT_AGENT_ROLE,
    DEFAULT_GRAPH_NODE,
    InstanceSummary,
    ReconstructedRun,
    RunStart,
)


class PostgresTraceRecorder:
    """Persist traces via SQLAlchemy sessions (Postgres or SQLite)."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sessions = session_factory

    def start_run(self, info: RunStart) -> str:
        run_id = str(uuid4())
        with self._sessions() as session:
            session.add(
                Run(
                    id=run_id,
                    config_hash=info.config_hash,
                    experiment_name=info.experiment_name,
                    prompt_version=info.prompt_version,
                    model_id=info.model_id,
                    seed=info.seed,
                    git_sha=info.git_sha,
                    status="running",
                    meta=info.meta,
                    variant_config_hash=info.variant_config_hash,
                )
            )
            session.commit()
        return run_id

    def start_instance(self, run_id: str, instance_id: str) -> str:
        run_instance_id = str(uuid4())
        with self._sessions() as session:
            session.add(
                RunInstance(
                    id=run_instance_id,
                    run_id=run_id,
                    instance_id=instance_id,
                    status="running",
                )
            )
            session.commit()
        return run_instance_id

    def record_step(
        self,
        run_instance_id: str,
        step_index: int,
        kind: str,
        detail: dict[str, Any],
        *,
        agent_role: str = DEFAULT_AGENT_ROLE,
        graph_node: str = DEFAULT_GRAPH_NODE,
    ) -> None:
        with self._sessions() as session:
            session.add(
                Step(
                    id=str(uuid4()),
                    run_instance_id=run_instance_id,
                    step_index=step_index,
                    kind=kind,
                    detail=detail,
                    agent_role=agent_role,
                    graph_node=graph_node,
                )
            )
            session.commit()

    def record_llm_call(
        self,
        run_instance_id: str,
        step_index: int,
        *,
        messages: list[ChatMessage],
        response_content: str | None,
        tool_calls: list[dict[str, Any]] | None,
        usage: TokenUsage,
        cost_usd: float,
        finish_reason: str | None,
        latency_ms: float,
        cached: bool,
        agent_role: str = DEFAULT_AGENT_ROLE,
        graph_node: str = DEFAULT_GRAPH_NODE,
    ) -> None:
        with self._sessions() as session:
            session.add(
                LLMCall(
                    id=str(uuid4()),
                    run_instance_id=run_instance_id,
                    step_index=step_index,
                    input_tokens=usage.input_tokens,
                    output_tokens=usage.output_tokens,
                    cost_usd=cost_usd,
                    latency_ms=latency_ms,
                    cached=1 if cached else 0,
                    finish_reason=finish_reason,
                    messages=[m.model_dump(mode="json") for m in messages],
                    response={
                        "content": response_content,
                        "tool_calls": tool_calls,
                    },
                    agent_role=agent_role,
                    graph_node=graph_node,
                )
            )
            session.commit()

    def record_tool_call(
        self,
        run_instance_id: str,
        step_index: int,
        *,
        tool_name: str,
        arguments: dict[str, Any],
        ok: bool,
        output: str,
        error: str | None,
        agent_role: str = DEFAULT_AGENT_ROLE,
        graph_node: str = DEFAULT_GRAPH_NODE,
    ) -> None:
        with self._sessions() as session:
            session.add(
                ToolCall(
                    id=str(uuid4()),
                    run_instance_id=run_instance_id,
                    step_index=step_index,
                    tool_name=tool_name,
                    arguments=arguments,
                    ok=1 if ok else 0,
                    output=output,
                    error=error,
                    agent_role=agent_role,
                    graph_node=graph_node,
                )
            )
            session.commit()

    def finish_instance(self, run_instance_id: str, summary: InstanceSummary) -> None:
        with self._sessions() as session:
            row = session.get(RunInstance, run_instance_id)
            if row is None:
                raise KeyError(f"unknown run_instance_id: {run_instance_id}")
            row.status = summary.status
            row.termination_reason = summary.termination_reason
            row.patch = summary.patch
            row.steps = summary.steps
            row.llm_calls = summary.llm_calls
            row.total_cost_usd = summary.total_cost_usd
            row.wall_seconds = summary.wall_seconds
            row.error = summary.error
            row.finished_at = datetime.now(UTC)
            session.commit()

    def finish_run(self, run_id: str, status: str = "completed") -> None:
        with self._sessions() as session:
            row = session.get(Run, run_id)
            if row is None:
                raise KeyError(f"unknown run_id: {run_id}")
            row.status = status
            row.finished_at = datetime.now(UTC)
            session.commit()

    def record_eval_result(
        self,
        run_instance_id: str,
        *,
        resolved: bool | None,
        harness_log: str | None,
        meta: dict[str, Any] | None = None,
    ) -> None:
        with self._sessions() as session:
            existing = session.scalars(
                select(EvalResult).where(EvalResult.run_instance_id == run_instance_id)
            ).first()
            resolved_int: int | None
            if resolved is None:
                resolved_int = None
            else:
                resolved_int = 1 if resolved else 0
            if existing is None:
                session.add(
                    EvalResult(
                        id=str(uuid4()),
                        run_instance_id=run_instance_id,
                        resolved=resolved_int,
                        harness_log=harness_log,
                        meta=meta,
                    )
                )
            else:
                existing.resolved = resolved_int
                existing.harness_log = harness_log
                existing.meta = meta
            session.commit()

    def reconstruct(self, run_id: str) -> ReconstructedRun:
        with self._sessions() as session:
            run = session.get(Run, run_id)
            if run is None:
                raise KeyError(f"unknown run_id: {run_id}")
            instances = session.scalars(
                select(RunInstance)
                .where(RunInstance.run_id == run_id)
                .order_by(RunInstance.created_at)
            ).all()
            rebuilt: list[dict[str, Any]] = []
            for inst in instances:
                steps = session.scalars(
                    select(Step)
                    .where(Step.run_instance_id == inst.id)
                    .order_by(Step.step_index, Step.created_at)
                ).all()
                llm_calls = session.scalars(
                    select(LLMCall)
                    .where(LLMCall.run_instance_id == inst.id)
                    .order_by(LLMCall.step_index, LLMCall.created_at)
                ).all()
                tool_calls = session.scalars(
                    select(ToolCall)
                    .where(ToolCall.run_instance_id == inst.id)
                    .order_by(ToolCall.step_index, ToolCall.created_at)
                ).all()
                eval_row = inst.eval_result
                rebuilt.append(
                    {
                        "run_instance_id": inst.id,
                        "instance_id": inst.instance_id,
                        "status": inst.status,
                        "termination_reason": inst.termination_reason,
                        "patch": inst.patch,
                        "steps": inst.steps,
                        "llm_calls": inst.llm_calls,
                        "total_cost_usd": inst.total_cost_usd,
                        "wall_seconds": inst.wall_seconds,
                        "error": inst.error,
                        "resolved": (
                            None
                            if eval_row is None or eval_row.resolved is None
                            else bool(eval_row.resolved)
                        ),
                        "harness_log": None if eval_row is None else eval_row.harness_log,
                        "steps_detail": [
                            {
                                "step_index": s.step_index,
                                "kind": s.kind,
                                "detail": s.detail,
                                "agent_role": s.agent_role,
                                "graph_node": s.graph_node,
                            }
                            for s in steps
                        ],
                        "llm_calls_detail": [
                            {
                                "step_index": c.step_index,
                                "input_tokens": c.input_tokens,
                                "output_tokens": c.output_tokens,
                                "cost_usd": c.cost_usd,
                                "latency_ms": c.latency_ms,
                                "cached": bool(c.cached),
                                "finish_reason": c.finish_reason,
                                "messages": c.messages,
                                "response": c.response,
                                "agent_role": c.agent_role,
                                "graph_node": c.graph_node,
                            }
                            for c in llm_calls
                        ],
                        "tool_calls_detail": [
                            {
                                "step_index": t.step_index,
                                "tool_name": t.tool_name,
                                "arguments": t.arguments,
                                "ok": bool(t.ok),
                                "output": t.output,
                                "error": t.error,
                                "agent_role": t.agent_role,
                                "graph_node": t.graph_node,
                            }
                            for t in tool_calls
                        ],
                    }
                )
            return ReconstructedRun(
                run_id=run.id,
                config_hash=run.config_hash,
                experiment_name=run.experiment_name,
                prompt_version=run.prompt_version,
                model_id=run.model_id,
                seed=run.seed,
                status=run.status,
                instances=rebuilt,
            )
