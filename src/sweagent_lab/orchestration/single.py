"""Single-agent orchestrator wrapping Phase 1 ReActAgent."""

from __future__ import annotations

from sweagent_lab.agent.react import ReActAgent
from sweagent_lab.data.models import AgentTask
from sweagent_lab.experiments.variant import VariantConfig
from sweagent_lab.llm.protocol import LLMClient
from sweagent_lab.orchestration.budget import SharedBudget
from sweagent_lab.orchestration.types import RunResult
from sweagent_lab.sandbox.protocol import Sandbox
from sweagent_lab.tools.factory import build_default_registry
from sweagent_lab.tracing.protocol import TraceRecorder

DEFAULT_AGENT_ROLE = "single"
DEFAULT_GRAPH_NODE = "single_agent"


class SingleAgentOrchestrator:
    """Phase 1 ReAct path behind the Orchestrator protocol."""

    def __init__(
        self,
        *,
        llm: LLMClient,
        prompt_version: str = "react_v1",
        recorder: TraceRecorder | None = None,
        run_instance_id: str | None = None,
        agent_role: str = DEFAULT_AGENT_ROLE,
        graph_node: str = DEFAULT_GRAPH_NODE,
    ) -> None:
        self._llm = llm
        self._prompt_version = prompt_version
        self._recorder = recorder
        self._run_instance_id = run_instance_id
        self._agent_role = agent_role
        self._graph_node = graph_node

    def run(
        self,
        task: AgentTask,
        sandbox: Sandbox,
        budget: SharedBudget,
        config: VariantConfig,
    ) -> RunResult:
        if config.topology != "single":
            raise ValueError(
                f"SingleAgentOrchestrator only supports topology='single', got {config.topology!r}"
            )
        tools = build_default_registry(sandbox)
        agent = ReActAgent(
            llm=self._llm,
            sandbox=sandbox,
            tools=tools,
            budget=budget.to_budget_config(),
            prompt_version=self._prompt_version,
            recorder=self._recorder,
            run_instance_id=self._run_instance_id,
            agent_role=self._agent_role,
            graph_node=self._graph_node,
        )
        result = agent.run(task)
        budget.record_usage(
            steps=result.steps,
            cost_usd=result.total_cost_usd,
            wall_seconds=result.wall_seconds,
        )
        return RunResult.from_agent_result(
            result,
            agent_role=self._agent_role,
            graph_node=self._graph_node,
        )
