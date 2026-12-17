"""Build an Orchestrator from VariantConfig topology."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sweagent_lab.agents.protocol import Role
from sweagent_lab.agents.types import RoleName
from sweagent_lab.config.models import ModelConfig
from sweagent_lab.experiments.variant import VariantConfig
from sweagent_lab.llm.protocol import LLMClient
from sweagent_lab.orchestration.langgraph_impl.coordinator import roles_for_topology
from sweagent_lab.orchestration.langgraph_impl.orchestrator import LangGraphOrchestrator
from sweagent_lab.orchestration.protocol import Orchestrator
from sweagent_lab.orchestration.single import SingleAgentOrchestrator
from sweagent_lab.tracing.protocol import TraceRecorder


def build_orchestrator(
    config: VariantConfig,
    *,
    llm: LLMClient,
    experiment_model: ModelConfig,
    roles: Mapping[RoleName, Role] | None = None,
    checkpointer: Any | None = None,
    thread_id: str | None = None,
    recorder: TraceRecorder | None = None,
    run_instance_id: str | None = None,
    prompt_version: str = "react_v1",
    interrupt_after: list[str] | None = None,
) -> Orchestrator:
    """Return SingleAgent or LangGraph orchestrator for ``config.topology``.

    Multi topologies require an injected ``roles`` map (P2-M5 production roles;
    P2-M2 tests use ScriptedRole stubs). Disabled/skipped roles are omitted from
    the graph and add zero LLM calls.
    """
    if config.routing_mode != "rule":
        raise ValueError(f"unsupported routing_mode={config.routing_mode!r}")
    if config.topology == "single":
        return SingleAgentOrchestrator(
            llm=llm,
            prompt_version=prompt_version,
            recorder=recorder,
            run_instance_id=run_instance_id,
        )
    if config.topology in {"multi3", "multi5"}:
        if roles is None:
            raise ValueError(
                f"topology={config.topology!r} requires roles=... "
                "(inject Role implementations; stubs OK until P2-M5)"
            )
        needed = set(roles_for_topology(config.topology))
        enabled = set(config.roles_enabled)
        if needed - enabled:
            raise ValueError(
                f"roles_enabled {sorted(enabled)} missing topology roles {sorted(needed - enabled)}"
            )
        return LangGraphOrchestrator(
            roles=roles,
            experiment_model=experiment_model,
            checkpointer=checkpointer,
            thread_id=thread_id,
            recorder=recorder,
            run_instance_id=run_instance_id,
            interrupt_after=interrupt_after,
        )
    raise ValueError(f"unknown topology: {config.topology!r}")
