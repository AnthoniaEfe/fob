"""TraceRecorder protocol and shared DTOs."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from sweagent_lab.llm.types import ChatMessage, TokenUsage

DEFAULT_AGENT_ROLE = "single"
DEFAULT_GRAPH_NODE = "single_agent"


@dataclass(frozen=True)
class RunStart:
    """Metadata recorded when a run begins."""

    config_hash: str
    experiment_name: str
    prompt_version: str
    model_id: str
    seed: int
    git_sha: str | None = None
    meta: dict[str, Any] | None = None
    variant_config_hash: str | None = None


@dataclass(frozen=True)
class InstanceSummary:
    """Aggregates written when an instance finishes."""

    status: str
    termination_reason: str | None
    patch: str
    steps: int
    llm_calls: int
    total_cost_usd: float
    wall_seconds: float
    error: str | None = None


@dataclass
class ReconstructedRun:
    """Full run rebuilt from storage for analysis / tests."""

    run_id: str
    config_hash: str
    experiment_name: str
    prompt_version: str
    model_id: str
    seed: int
    status: str
    instances: list[dict[str, Any]] = field(default_factory=list)


@runtime_checkable
class TraceRecorder(Protocol):
    """Persist agent / eval traces for reconstruction and cost queries."""

    def start_run(self, info: RunStart) -> str:
        """Create a run row; return run_id."""

    def start_instance(self, run_id: str, instance_id: str) -> str:
        """Create a run_instance row; return run_instance_id."""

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
        """Append an ordered step."""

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
        """Persist one LLM completion."""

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
        """Persist one tool invocation."""

    def finish_instance(self, run_instance_id: str, summary: InstanceSummary) -> None:
        """Mark instance complete and store aggregates."""

    def finish_run(self, run_id: str, status: str = "completed") -> None:
        """Mark run complete."""

    def record_eval_result(
        self,
        run_instance_id: str,
        *,
        resolved: bool | None,
        harness_log: str | None,
        meta: dict[str, Any] | None = None,
    ) -> None:
        """Store official harness outcome for an instance."""

    def reconstruct(self, run_id: str) -> ReconstructedRun:
        """Rebuild a run (instances, steps, calls) from storage."""
