"""Helpers to finish instance traces from AgentResult."""

from __future__ import annotations

from sweagent_lab.agent.types import AgentResult
from sweagent_lab.tracing.protocol import InstanceSummary, TraceRecorder


def finish_from_agent_result(
    recorder: TraceRecorder,
    run_instance_id: str,
    result: AgentResult,
    *,
    status: str = "completed",
) -> None:
    """Write InstanceSummary derived from an AgentResult."""
    recorder.finish_instance(
        run_instance_id,
        InstanceSummary(
            status=status if result.error is None else "error",
            termination_reason=result.termination_reason,
            patch=result.patch,
            steps=result.steps,
            llm_calls=result.llm_calls,
            total_cost_usd=result.total_cost_usd,
            wall_seconds=result.wall_seconds,
            error=result.error,
        ),
    )
