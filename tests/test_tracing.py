"""M6: reconstructable runs and cost/call totals (SQLite + JSONL)."""

from __future__ import annotations

import json
from pathlib import Path

from fake_sandbox import FakeSandbox, make_instance
from sweagent_lab.agent.react import ReActAgent
from sweagent_lab.agent.types import AgentResult
from sweagent_lab.config.models import BudgetConfig
from sweagent_lab.data.models import to_agent_task
from sweagent_lab.db.session import create_engine_from_url, create_session_factory, init_db
from sweagent_lab.llm.fake import FakeLLMClient
from sweagent_lab.llm.types import ChatMessage, LLMResponse, TokenUsage, ToolCallRequest
from sweagent_lab.tools.factory import build_default_registry
from sweagent_lab.tracing.jsonl import JsonlTraceRecorder
from sweagent_lab.tracing.postgres import PostgresTraceRecorder
from sweagent_lab.tracing.protocol import RunStart, TraceRecorder
from sweagent_lab.tracing.query import query_run_cost_totals
from sweagent_lab.tracing.record import finish_from_agent_result


def _assistant_tools(*calls: ToolCallRequest) -> LLMResponse:
    return LLMResponse(
        message=ChatMessage(role="assistant", content=None, tool_calls=list(calls)),
        tool_calls=list(calls),
        usage=TokenUsage(input_tokens=10, output_tokens=5),
        cost_usd=0.001,
        latency_ms=1.0,
    )


def _tc(name: str, arguments: dict[str, object], call_id: str = "1") -> ToolCallRequest:
    return ToolCallRequest(id=call_id, name=name, arguments=json.dumps(arguments))


def _run_start() -> RunStart:
    return RunStart(
        config_hash="sha256:deadbeef",
        experiment_name="m6_test",
        prompt_version="react_v1",
        model_id="fake",
        seed=0,
        git_sha="abc123",
    )


def _scripted_agent(
    tmp_path: Path,
    recorder: TraceRecorder,
    run_instance_id: str,
) -> AgentResult:
    sandbox = FakeSandbox(tmp_path / "repo")
    instance = make_instance()
    sandbox.start(instance)
    sandbox.write_file("app.py", "def add(a, b):\n    return a - b\n")
    edit = _tc(
        "edit_file",
        {"path": "app.py", "old_str": "return a - b", "new_str": "return a + b"},
        "c1",
    )
    llm = FakeLLMClient(
        [
            _assistant_tools(edit),
            _assistant_tools(_tc("submit", {}, "c2")),
        ]
    )
    agent = ReActAgent(
        llm=llm,
        sandbox=sandbox,
        tools=build_default_registry(sandbox),
        budget=BudgetConfig(max_steps=10, max_usd=1.0, max_wall_seconds=60),
        prompt_version="react_v1",
        recorder=recorder,
        run_instance_id=run_instance_id,
    )
    return agent.run(to_agent_task(instance))


def test_postgres_sqlite_reconstruct_and_cost_match(tmp_path: Path) -> None:
    engine = create_engine_from_url(f"sqlite:///{tmp_path / 'traces.db'}")
    init_db(engine)
    recorder = PostgresTraceRecorder(create_session_factory(engine))

    run_id = recorder.start_run(_run_start())
    ri_id = recorder.start_instance(run_id, "demo__repo-1")
    result = _scripted_agent(tmp_path, recorder, ri_id)
    finish_from_agent_result(recorder, ri_id, result)
    recorder.finish_run(run_id)

    rebuilt = recorder.reconstruct(run_id)
    assert rebuilt.run_id == run_id
    assert rebuilt.config_hash == "sha256:deadbeef"
    assert rebuilt.experiment_name == "m6_test"
    assert rebuilt.status == "completed"
    assert len(rebuilt.instances) == 1
    inst = rebuilt.instances[0]
    assert inst["instance_id"] == "demo__repo-1"
    assert inst["termination_reason"] == "submit"
    assert inst["llm_calls"] == 2
    assert abs(float(inst["total_cost_usd"]) - 0.002) < 1e-9
    assert len(inst["llm_calls_detail"]) == 2
    assert len(inst["tool_calls_detail"]) == 2
    assert any(s["kind"] == "llm" for s in inst["steps_detail"])
    assert any(t["tool_name"] == "submit" for t in inst["tool_calls_detail"])
    assert "app.py" in (inst["patch"] or "")

    totals = query_run_cost_totals(rebuilt)
    assert totals.match
    assert totals.logged_llm_calls == 2
    assert totals.summed_llm_calls == 2
    assert abs(totals.logged_cost_usd - 0.002) < 1e-9
    assert abs(totals.summed_cost_usd - 0.002) < 1e-9


def test_jsonl_reconstruct_and_cost_match(tmp_path: Path) -> None:
    recorder = JsonlTraceRecorder(tmp_path / "jsonl")
    run_id = recorder.start_run(_run_start())
    ri_id = recorder.start_instance(run_id, "demo__repo-1")
    result = _scripted_agent(tmp_path, recorder, ri_id)
    finish_from_agent_result(recorder, ri_id, result)
    recorder.finish_run(run_id)

    rebuilt = recorder.reconstruct(run_id)
    assert rebuilt.status == "completed"
    assert len(rebuilt.instances) == 1
    inst = rebuilt.instances[0]
    assert inst["llm_calls"] == 2
    assert len(inst["llm_calls_detail"]) == 2
    assert inst["llm_calls_detail"][0]["messages"] is not None

    totals = query_run_cost_totals(rebuilt)
    assert totals.match
    assert totals.logged_llm_calls == totals.summed_llm_calls == 2
