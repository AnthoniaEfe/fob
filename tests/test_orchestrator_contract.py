"""Shared Orchestrator contract: SingleAgent + LangGraph satisfy the Protocol."""

from __future__ import annotations

import json
from pathlib import Path

from fake_sandbox import FakeSandbox, make_instance
from sweagent_lab.config.models import BudgetConfig, ModelConfig
from sweagent_lab.data.models import to_agent_task
from sweagent_lab.experiments.variant import VariantConfig, multi5_variant, single_variant
from sweagent_lab.llm.fake import FakeLLMClient
from sweagent_lab.llm.types import ChatMessage, LLMResponse, TokenUsage, ToolCallRequest
from sweagent_lab.orchestration.budget import SharedBudget
from sweagent_lab.orchestration.factory import build_orchestrator
from sweagent_lab.orchestration.langgraph_impl.stubs import success_roles
from sweagent_lab.orchestration.protocol import Orchestrator
from sweagent_lab.orchestration.types import RunResult


def _model() -> ModelConfig:
    return ModelConfig(
        provider="openai",
        model_id="fake",
        temperature=0.0,
        max_output_tokens=128,
        input_usd_per_1m_tokens=1.0,
        output_usd_per_1m_tokens=2.0,
    )


def _assistant_tools(*calls: ToolCallRequest) -> LLMResponse:
    return LLMResponse(
        message=ChatMessage(role="assistant", content=None, tool_calls=list(calls)),
        tool_calls=list(calls),
        usage=TokenUsage(input_tokens=10, output_tokens=5),
        cost_usd=0.001,
        latency_ms=1.0,
    )


def _tc(name: str, arguments: dict[str, object], call_id: str) -> ToolCallRequest:
    return ToolCallRequest(id=call_id, name=name, arguments=json.dumps(arguments))


def _single_script() -> list[LLMResponse]:
    edit = _tc(
        "edit_file",
        {"path": "app.py", "old_str": "return a - b", "new_str": "return a + b"},
        "c1",
    )
    return [
        _assistant_tools(edit),
        _assistant_tools(_tc("submit", {}, "c2")),
    ]


def _assert_run_result_shape(result: RunResult) -> None:
    assert isinstance(result, RunResult)
    assert result.instance_id
    assert result.termination_reason
    assert isinstance(result.patch, str)
    assert result.steps >= 0
    assert result.llm_calls >= 0
    assert result.total_cost_usd >= 0.0
    assert result.wall_seconds >= 0.0
    assert isinstance(result.agent_role, str)
    assert isinstance(result.graph_node, str)


def test_single_agent_satisfies_contract(tmp_path: Path) -> None:
    sandbox = FakeSandbox(tmp_path / "s")
    instance = make_instance()
    sandbox.start(instance)
    sandbox.write_file("app.py", "def add(a, b):\n    return a - b\n")
    orch: Orchestrator = build_orchestrator(
        single_variant(),
        llm=FakeLLMClient(_single_script()),
        experiment_model=_model(),
    )
    assert isinstance(orch, Orchestrator)
    result = orch.run(
        to_agent_task(instance),
        sandbox,
        SharedBudget.from_budget_config(
            BudgetConfig(max_steps=10, max_usd=1.0, max_wall_seconds=60)
        ),
        single_variant(),
    )
    _assert_run_result_shape(result)
    assert result.termination_reason == "submit"
    assert result.agent_role == "single"


def test_langgraph_satisfies_contract(tmp_path: Path) -> None:
    sandbox = FakeSandbox(tmp_path / "m")
    instance = make_instance()
    sandbox.start(instance)
    orch: Orchestrator = build_orchestrator(
        multi5_variant(),
        llm=FakeLLMClient([]),
        experiment_model=_model(),
        roles=success_roles(),
    )
    assert isinstance(orch, Orchestrator)
    result = orch.run(
        to_agent_task(instance),
        sandbox,
        SharedBudget.from_budget_config(
            BudgetConfig(max_steps=50, max_usd=10.0, max_wall_seconds=60)
        ),
        multi5_variant(),
    )
    _assert_run_result_shape(result)
    assert result.termination_reason == "submit"
    assert result.patch
    assert result.graph_node == "finalize"


def test_factory_rejects_llm_router() -> None:
    invalid = VariantConfig.model_construct(
        schema_version=1,
        name="bad",
        topology="multi5",
        roles_enabled=["planner", "researcher", "developer", "tester", "reviewer"],
        role_models={},
        toolset_profile="least_privilege",
        routing_mode="llm_router",  # type: ignore[arg-type]
        max_plan_revisions=2,
        max_dev_test_iters=3,
        max_review_rounds=2,
    )
    raised = False
    try:
        build_orchestrator(
            invalid,
            llm=FakeLLMClient([]),
            experiment_model=_model(),
            roles=success_roles(),
        )
    except ValueError:
        raised = True
    assert raised
