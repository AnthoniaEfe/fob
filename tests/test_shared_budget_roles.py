"""P2-M1: shared budget enforcement across roles via BudgetedLLMClient."""

from __future__ import annotations

import pytest

from sweagent_lab.agents.protocol import RoleContext, RoleOutcome
from sweagent_lab.agents.routing import resolve_role_model
from sweagent_lab.agents.schemas import HandoffMessage, PlanPayload
from sweagent_lab.agents.types import RoleName
from sweagent_lab.config.models import ModelConfig
from sweagent_lab.data.models import AgentTask
from sweagent_lab.experiments.variant import VariantConfig
from sweagent_lab.llm.budgeted import BudgetedLLMClient, BudgetExhaustedError
from sweagent_lab.llm.fake import FakeLLMClient
from sweagent_lab.llm.types import ChatMessage, LLMResponse, TokenUsage
from sweagent_lab.orchestration.budget import SharedBudget
from sweagent_lab.orchestration.state import InstanceState
from sweagent_lab.tools.registry import ToolRegistry


def _resp(cost: float = 0.3) -> LLMResponse:
    return LLMResponse(
        message=ChatMessage(role="assistant", content="ok"),
        usage=TokenUsage(input_tokens=10, output_tokens=5),
        cost_usd=cost,
        latency_ms=1.0,
    )


def _model() -> ModelConfig:
    return ModelConfig(
        provider="openai",
        model_id="fake",
        temperature=0.0,
        max_output_tokens=128,
        input_usd_per_1m_tokens=1.0,
        output_usd_per_1m_tokens=2.0,
    )


class _StubRole:
    def __init__(self, role: RoleName, llm: BudgetedLLMClient) -> None:
        self._name = role
        self._llm = llm.with_role(role)

    @property
    def name(self) -> RoleName:
        return self._name

    def run(self, ctx: RoleContext) -> RoleOutcome:
        del ctx
        self._llm.complete([ChatMessage(role="user", content="go")])
        handoff = HandoffMessage.from_payload(
            from_role=self._name,
            to_role=None,
            summary="done",
            payload=PlanPayload(goal="x"),
        )
        return RoleOutcome(handoff=handoff, llm_calls=1)


def _ctx(
    *,
    role: RoleName,
    budget: SharedBudget,
    model: ModelConfig,
) -> RoleContext:
    return RoleContext(
        task=AgentTask(
            instance_id="i",
            repo="r/r",
            base_commit="0" * 40,
            problem_statement="p",
        ),
        state=InstanceState(instance_id="i"),
        tools=ToolRegistry(),
        budget=budget,
        model=model,
        agent_role=role,
        graph_node=role,
    )


def test_budget_shared_across_two_roles_then_refused() -> None:
    budget = SharedBudget(max_steps=10, max_usd=0.5, max_wall_seconds=60)
    fake = FakeLLMClient([_resp(0.3), _resp(0.3), _resp(0.3)])
    client = BudgetedLLMClient(fake, budget, agent_role="planner")
    planner = _StubRole("planner", client)
    researcher = _StubRole("researcher", client)
    model = _model()

    planner.run(_ctx(role="planner", budget=budget, model=model))
    assert abs(budget.usd_used - 0.3) < 1e-9
    assert client.usage.by_role["planner"]["llm_calls"] == 1

    with pytest.raises(BudgetExhaustedError) as excinfo:
        researcher.run(_ctx(role="researcher", budget=budget, model=model))
    assert excinfo.value.reason == "max_cost"
    assert budget.exhausted_reason() == "max_cost"
    # Planner usage retained; researcher call attempted but USD refused.
    assert "planner" in client.usage.by_role


def test_step_budget_refused_across_roles() -> None:
    budget = SharedBudget(max_steps=1, max_usd=10.0, max_wall_seconds=60)
    fake = FakeLLMClient([_resp(0.01), _resp(0.01)])
    client = BudgetedLLMClient(fake, budget, agent_role="planner")
    planner = _StubRole("planner", client)
    developer = _StubRole("developer", client)
    model = _model()
    planner.run(_ctx(role="planner", budget=budget, model=model))
    with pytest.raises(BudgetExhaustedError) as excinfo:
        developer.run(_ctx(role="developer", budget=budget, model=model))
    assert excinfo.value.reason == "max_steps"


def test_disabled_role_adds_zero_cost() -> None:
    variant = VariantConfig(
        schema_version=1,
        name="no_reviewer",
        topology="multi3",
        roles_enabled=["planner", "developer", "tester"],
    )
    with pytest.raises(ValueError, match="disabled"):
        resolve_role_model(variant, "reviewer", _model())
    assert "reviewer" not in variant.roles_enabled
