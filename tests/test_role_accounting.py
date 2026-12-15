"""P2-M1: per-role token/cost accounting from traces and live ledger."""

from __future__ import annotations

from pathlib import Path

from fake_sandbox import FakeSandbox, make_instance
from sweagent_lab.agents.accounting import accounting_from_instance, accounting_from_llm_calls
from sweagent_lab.data.models import to_agent_task
from sweagent_lab.db.session import create_engine_from_url, create_session_factory, init_db
from sweagent_lab.experiments.variant import single_variant
from sweagent_lab.llm.budgeted import BudgetedLLMClient
from sweagent_lab.llm.fake import FakeLLMClient
from sweagent_lab.llm.types import ChatMessage, LLMResponse, TokenUsage, ToolCallRequest
from sweagent_lab.orchestration.budget import SharedBudget
from sweagent_lab.orchestration.single import SingleAgentOrchestrator
from sweagent_lab.tracing.postgres import PostgresTraceRecorder
from sweagent_lab.tracing.protocol import RunStart
from sweagent_lab.tracing.record import finish_from_agent_result


def _resp(*, cost: float, inp: int, out: int) -> LLMResponse:
    return LLMResponse(
        message=ChatMessage(role="assistant", content="ok"),
        usage=TokenUsage(input_tokens=inp, output_tokens=out),
        cost_usd=cost,
        latency_ms=1.0,
    )


def _tool_then_submit() -> list[LLMResponse]:
    return [
        LLMResponse(
            message=ChatMessage(
                role="assistant",
                content=None,
                tool_calls=[
                    ToolCallRequest(
                        id="1",
                        name="run_command",
                        arguments='{"command":"echo hi"}',
                    )
                ],
            ),
            tool_calls=[
                ToolCallRequest(
                    id="1",
                    name="run_command",
                    arguments='{"command":"echo hi"}',
                )
            ],
            usage=TokenUsage(input_tokens=20, output_tokens=5),
            cost_usd=0.01,
            latency_ms=1.0,
        ),
        LLMResponse(
            message=ChatMessage(
                role="assistant",
                content=None,
                tool_calls=[ToolCallRequest(id="2", name="submit", arguments="{}")],
            ),
            tool_calls=[ToolCallRequest(id="2", name="submit", arguments="{}")],
            usage=TokenUsage(input_tokens=15, output_tokens=3),
            cost_usd=0.005,
            latency_ms=1.0,
        ),
    ]


def test_accounting_from_llm_call_rows() -> None:
    rows = [
        {
            "agent_role": "planner",
            "input_tokens": 10,
            "output_tokens": 2,
            "cost_usd": 0.1,
        },
        {
            "agent_role": "developer",
            "input_tokens": 30,
            "output_tokens": 8,
            "cost_usd": 0.2,
        },
        {
            "agent_role": "planner",
            "input_tokens": 5,
            "output_tokens": 1,
            "cost_usd": 0.05,
        },
    ]
    report = accounting_from_llm_calls(rows)
    assert report.total_llm_calls == 3
    assert abs(report.total_cost_usd - 0.35) < 1e-9
    assert report.by_role["planner"].llm_calls == 2
    assert report.by_role["planner"].input_tokens == 15
    assert report.by_role["developer"].llm_calls == 1


def test_budgeted_client_per_role_ledger() -> None:
    budget = SharedBudget(max_steps=20, max_usd=5.0, max_wall_seconds=120)
    fake = FakeLLMClient(
        [
            _resp(cost=0.01, inp=20, out=5),
            _resp(cost=0.005, inp=15, out=3),
        ]
    )
    client = BudgetedLLMClient(fake, budget, agent_role="planner")
    client.complete([ChatMessage(role="user", content="a")])
    client.with_role("developer").complete([ChatMessage(role="user", content="b")])
    assert client.usage.by_role["planner"]["llm_calls"] == 1
    assert client.usage.by_role["developer"]["llm_calls"] == 1
    assert budget.tokens_used == 20 + 5 + 15 + 3


def test_orchestrator_traces_carry_role(tmp_path: Path) -> None:
    engine = create_engine_from_url(f"sqlite:///{tmp_path / 't.db'}")
    init_db(engine)
    recorder = PostgresTraceRecorder(create_session_factory(engine))
    run_id = recorder.start_run(
        RunStart(
            config_hash="sha256:x",
            experiment_name="m1",
            prompt_version="react_v1",
            model_id="fake",
            seed=0,
            variant_config_hash="sha256:var",
        )
    )
    instance = make_instance()
    ri = recorder.start_instance(run_id, instance.instance_id)
    sandbox = FakeSandbox(tmp_path / "repo")
    sandbox.start(instance)
    orch = SingleAgentOrchestrator(
        llm=FakeLLMClient(_tool_then_submit()),
        recorder=recorder,
        run_instance_id=ri,
        agent_role="single",
        graph_node="single_agent",
    )
    result = orch.run(
        to_agent_task(instance),
        sandbox,
        SharedBudget(max_steps=30, max_usd=5.0, max_wall_seconds=120),
        single_variant(),
    )
    finish_from_agent_result(recorder, ri, result.to_agent_result())
    recorder.finish_run(run_id)
    rebuilt = recorder.reconstruct(run_id)
    inst = rebuilt.instances[0]
    detail = list(inst.get("llm_calls_detail") or [])
    assert detail
    for call in detail:
        assert call.get("agent_role") == "single"
    report = accounting_from_instance(inst)
    assert report.total_llm_calls >= 1
    assert "single" in report.by_role
