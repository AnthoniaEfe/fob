"""P2-M2: LangGraph path coverage with ScriptedRole stubs (FakeLLM optional)."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from fake_sandbox import FakeSandbox, make_instance
from sweagent_lab.agents.protocol import Role
from sweagent_lab.agents.types import RoleName
from sweagent_lab.config.models import BudgetConfig, ModelConfig
from sweagent_lab.data.models import to_agent_task
from sweagent_lab.experiments.loader import load_variant
from sweagent_lab.experiments.variant import VariantConfig, multi3_variant, multi5_variant
from sweagent_lab.llm.budgeted import BudgetedLLMClient
from sweagent_lab.llm.fake import FakeLLMClient
from sweagent_lab.llm.types import ChatMessage, LLMResponse, TokenUsage
from sweagent_lab.orchestration.budget import SharedBudget
from sweagent_lab.orchestration.langgraph_impl.orchestrator import LangGraphOrchestrator
from sweagent_lab.orchestration.langgraph_impl.stubs import (
    ScriptedRole,
    always_fail_tests_roles,
    always_reject_review_roles,
    fail_then_pass_roles,
    review_reject_then_approve_roles,
    success_roles,
)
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


def _budget(max_usd: float = 10.0, max_steps: int = 100) -> SharedBudget:
    return SharedBudget.from_budget_config(
        BudgetConfig(max_steps=max_steps, max_usd=max_usd, max_wall_seconds=60)
    )


def _run(
    tmp_path: Path,
    roles: Mapping[RoleName, Role],
    config: VariantConfig,
    *,
    budget: SharedBudget | None = None,
) -> RunResult:
    sandbox = FakeSandbox(tmp_path / "repo")
    instance = make_instance()
    sandbox.start(instance)
    orch = LangGraphOrchestrator(roles=roles, experiment_model=_model())
    return orch.run(to_agent_task(instance), sandbox, budget or _budget(), config)


def test_success_path_multi5(tmp_path: Path) -> None:
    result = _run(tmp_path, success_roles(), multi5_variant())
    assert result.termination_reason == "submit"
    assert result.patch
    assert "patch v" in result.patch
    assert result.graph_node == "finalize"
    assert result.meta["last_loop_exit_reason"] == "success"


def test_success_path_multi3_skips_researcher_reviewer(tmp_path: Path) -> None:
    roles = success_roles()
    result = _run(tmp_path, roles, multi3_variant())
    assert result.termination_reason == "submit"
    assert isinstance(roles["researcher"], ScriptedRole)
    assert isinstance(roles["reviewer"], ScriptedRole)
    assert roles["researcher"]._calls == 0
    assert roles["reviewer"]._calls == 0
    assert roles["planner"]._calls == 1
    assert roles["developer"]._calls == 1
    assert roles["tester"]._calls == 1


def test_test_fail_loop_then_pass(tmp_path: Path) -> None:
    roles = fail_then_pass_roles()
    result = _run(tmp_path, roles, multi5_variant())
    assert result.termination_reason == "submit"
    assert roles["developer"]._calls == 2
    assert roles["tester"]._calls == 2
    assert result.meta["dev_test_iters"] == "1"


def test_review_reject_then_approve(tmp_path: Path) -> None:
    roles = review_reject_then_approve_roles()
    result = _run(tmp_path, roles, multi5_variant())
    assert result.termination_reason == "submit"
    assert roles["reviewer"]._calls == 2
    assert roles["developer"]._calls == 2
    assert result.meta["review_rounds"] == "1"


def test_dev_test_cap(tmp_path: Path) -> None:
    cfg = multi5_variant().model_copy(update={"max_dev_test_iters": 2})
    roles = always_fail_tests_roles()
    result = _run(tmp_path, roles, cfg)
    assert result.termination_reason == "dev_test_cap"
    assert result.meta["last_loop_exit_reason"] == "dev_test_cap"
    assert roles["tester"]._calls == 3


def test_review_cap(tmp_path: Path) -> None:
    cfg = multi5_variant().model_copy(update={"max_review_rounds": 1})
    roles = always_reject_review_roles()
    result = _run(tmp_path, roles, cfg)
    assert result.termination_reason == "review_cap"
    assert result.meta["last_loop_exit_reason"] == "review_cap"


def test_budget_exhaustion_mid_graph(tmp_path: Path) -> None:
    responses = [
        LLMResponse(
            message=ChatMessage(role="assistant", content="ok"),
            usage=TokenUsage(input_tokens=5, output_tokens=2),
            cost_usd=0.02,
            latency_ms=1.0,
        )
        for _ in range(10)
    ]
    fake = FakeLLMClient(responses)
    budget = _budget(max_usd=0.045, max_steps=100)
    billed = BudgetedLLMClient(fake, budget)
    roles = success_roles(llm=billed, charge_llm=True)
    result = _run(tmp_path, roles, multi5_variant(), budget=budget)
    assert result.termination_reason == "max_cost"
    assert result.error is not None


def test_yaml_variants_load() -> None:
    m3 = load_variant(Path("configs/variants/multi3.yaml"))
    m5 = load_variant(Path("configs/variants/multi5.yaml"))
    assert m3.topology == "multi3"
    assert m5.topology == "multi5"
    assert "researcher" not in m3.roles_enabled
    assert "reviewer" in m5.roles_enabled


def test_import_boundary_no_langgraph_outside_impl() -> None:
    """langgraph must only be imported under orchestration/langgraph_impl/."""
    root = Path("src/sweagent_lab")
    offenders: list[str] = []
    for path in root.rglob("*.py"):
        if "langgraph_impl" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        if "import langgraph" in text or "from langgraph" in text:
            offenders.append(str(path))
    assert offenders == [], f"langgraph leaked outside langgraph_impl: {offenders}"
