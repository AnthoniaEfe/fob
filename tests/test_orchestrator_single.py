"""P2-M0: SingleAgentOrchestrator matches Phase 1 ReActAgent on FakeLLM."""

from __future__ import annotations

import json
from pathlib import Path

from fake_sandbox import FakeSandbox, make_instance
from sweagent_lab.agent.react import ReActAgent
from sweagent_lab.config.models import BudgetConfig
from sweagent_lab.data.models import to_agent_task
from sweagent_lab.db.session import create_engine_from_url, create_session_factory, init_db
from sweagent_lab.experiments.variant import single_variant
from sweagent_lab.llm.fake import FakeLLMClient
from sweagent_lab.llm.types import ChatMessage, LLMResponse, TokenUsage, ToolCallRequest
from sweagent_lab.orchestration.budget import SharedBudget
from sweagent_lab.orchestration.single import SingleAgentOrchestrator
from sweagent_lab.tools.factory import build_default_registry
from sweagent_lab.tracing.postgres import PostgresTraceRecorder
from sweagent_lab.tracing.protocol import RunStart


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


def _script() -> list[LLMResponse]:
    edit = _tc(
        "edit_file",
        {"path": "app.py", "old_str": "return a - b", "new_str": "return a + b"},
        "c1",
    )
    return [
        _assistant_tools(edit),
        _assistant_tools(_tc("submit", {}, "c2")),
    ]


def test_orchestrator_matches_react_agent(tmp_path: Path) -> None:
    budget_cfg = BudgetConfig(max_steps=10, max_usd=1.0, max_wall_seconds=60)
    instance = make_instance()

    # Control: Phase 1 ReActAgent
    sb_a = FakeSandbox(tmp_path / "a")
    sb_a.start(instance)
    sb_a.write_file("app.py", "def add(a, b):\n    return a - b\n")
    llm_a = FakeLLMClient(_script())
    control = ReActAgent(
        llm=llm_a,
        sandbox=sb_a,
        tools=build_default_registry(sb_a),
        budget=budget_cfg,
        prompt_version="react_v1",
    )
    result_a = control.run(to_agent_task(instance))

    # Treatment: SingleAgentOrchestrator
    sb_b = FakeSandbox(tmp_path / "b")
    sb_b.start(instance)
    sb_b.write_file("app.py", "def add(a, b):\n    return a - b\n")
    llm_b = FakeLLMClient(_script())
    orch = SingleAgentOrchestrator(llm=llm_b, prompt_version="react_v1")
    result_b = orch.run(
        to_agent_task(instance),
        sb_b,
        SharedBudget.from_budget_config(budget_cfg),
        single_variant(),
    )

    assert result_b.termination_reason == result_a.termination_reason == "submit"
    assert result_b.llm_calls == result_a.llm_calls
    assert result_b.steps == result_a.steps
    assert abs(result_b.total_cost_usd - result_a.total_cost_usd) < 1e-9
    assert result_b.patch == result_a.patch
    assert [s.kind for s in result_b.trace] == [s.kind for s in result_a.trace]
    assert result_b.agent_role == "single"
    assert result_b.graph_node == "single_agent"


def test_orchestrator_records_role_node(tmp_path: Path) -> None:
    engine = create_engine_from_url(f"sqlite:///{tmp_path / 't.db'}")
    init_db(engine)
    recorder = PostgresTraceRecorder(create_session_factory(engine))
    run_id = recorder.start_run(
        RunStart(
            config_hash="sha256:x",
            experiment_name="p2m0",
            prompt_version="react_v1",
            model_id="fake",
            seed=0,
            variant_config_hash="sha256:var",
        )
    )
    ri = recorder.start_instance(run_id, "fake__repo-1")

    sandbox = FakeSandbox(tmp_path / "repo")
    instance = make_instance()
    sandbox.start(instance)
    sandbox.write_file("app.py", "def add(a, b):\n    return a - b\n")
    orch = SingleAgentOrchestrator(
        llm=FakeLLMClient(_script()),
        prompt_version="react_v1",
        recorder=recorder,
        run_instance_id=ri,
    )
    orch.run(
        to_agent_task(instance),
        sandbox,
        SharedBudget.from_budget_config(
            BudgetConfig(max_steps=10, max_usd=1.0, max_wall_seconds=60)
        ),
        single_variant(),
    )
    rebuilt = recorder.reconstruct(run_id)
    inst = rebuilt.instances[0]
    assert all(s["agent_role"] == "single" for s in inst["steps_detail"])
    assert all(s["graph_node"] == "single_agent" for s in inst["steps_detail"])
    assert all(c["agent_role"] == "single" for c in inst["llm_calls_detail"])
    assert all(t["graph_node"] == "single_agent" for t in inst["tool_calls_detail"])
