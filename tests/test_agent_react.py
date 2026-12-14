"""End-to-end ReActAgent with FakeLLMClient + FakeSandbox."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fake_sandbox import FakeSandbox, make_instance
from sweagent_lab.agent.react import ReActAgent
from sweagent_lab.config.models import BudgetConfig
from sweagent_lab.data.models import to_agent_task
from sweagent_lab.llm.fake import FakeLLMClient
from sweagent_lab.llm.types import ChatMessage, LLMResponse, TokenUsage, ToolCallRequest
from sweagent_lab.tools.factory import build_default_registry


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


def test_react_e2e_produces_patch(tmp_path: Path) -> None:
    sandbox = FakeSandbox(tmp_path)
    instance = make_instance()
    sandbox.start(instance)
    sandbox.write_file("app.py", "def add(a, b):\n    return a - b\n")

    edit = _tc(
        "edit_file",
        {"path": "app.py", "old_str": "return a - b", "new_str": "return a + b"},
        "c1",
    )
    script = [
        _assistant_tools(edit),
        _assistant_tools(_tc("submit", {}, "c2")),
    ]
    llm = FakeLLMClient(script)
    tools = build_default_registry(sandbox)
    agent = ReActAgent(
        llm=llm,
        sandbox=sandbox,
        tools=tools,
        budget=BudgetConfig(max_steps=10, max_usd=1.0, max_wall_seconds=60),
        prompt_version="react_v1",
    )
    result = agent.run(to_agent_task(instance))
    assert result.termination_reason == "submit"
    assert "app.py" in result.patch
    assert "a + b" in result.patch or "+b" in result.patch.replace(" ", "")
    assert result.llm_calls == 2
    assert result.steps >= 2
    assert len(result.trace) >= 2
    assert sandbox.read_file("app.py").decode().find("a + b") >= 0


def test_react_stops_on_max_steps(tmp_path: Path) -> None:
    sandbox = FakeSandbox(tmp_path)
    instance = make_instance()
    sandbox.start(instance)
    # Never submit — only list_dir forever.
    script = [_assistant_tools(_tc("list_dir", {"path": "."}, f"c{i}")) for i in range(5)]
    llm = FakeLLMClient(script)
    agent = ReActAgent(
        llm=llm,
        sandbox=sandbox,
        tools=build_default_registry(sandbox),
        budget=BudgetConfig(max_steps=2, max_usd=10.0, max_wall_seconds=60),
    )
    result = agent.run(to_agent_task(instance))
    assert result.termination_reason == "max_steps"
    assert result.steps == 2


def test_react_malformed_arguments_then_submit(tmp_path: Path) -> None:
    sandbox = FakeSandbox(tmp_path)
    instance = make_instance()
    sandbox.start(instance)
    bad = ToolCallRequest(id="b1", name="edit_file", arguments="NOT_JSON")
    script = [
        _assistant_tools(bad),
        _assistant_tools(_tc("submit", {}, "s1")),
    ]
    llm = FakeLLMClient(script)
    agent = ReActAgent(
        llm=llm,
        sandbox=sandbox,
        tools=build_default_registry(sandbox),
        budget=BudgetConfig(max_steps=10, max_usd=1.0, max_wall_seconds=60),
        malformed_tool_call_retries=3,
    )
    result = agent.run(to_agent_task(instance))
    assert result.termination_reason == "submit"


def test_react_no_tool_calls_hits_malformed_cap(tmp_path: Path) -> None:
    sandbox = FakeSandbox(tmp_path)
    instance = make_instance()
    sandbox.start(instance)
    text_only = LLMResponse(
        message=ChatMessage(role="assistant", content="thinking only"),
        usage=TokenUsage(input_tokens=1, output_tokens=1),
        cost_usd=0.0,
        latency_ms=0.0,
    )
    llm = FakeLLMClient([text_only, text_only, text_only])
    agent = ReActAgent(
        llm=llm,
        sandbox=sandbox,
        tools=build_default_registry(sandbox),
        budget=BudgetConfig(max_steps=10, max_usd=1.0, max_wall_seconds=60),
        malformed_tool_call_retries=3,
    )
    result = agent.run(to_agent_task(instance))
    assert result.termination_reason == "malformed_tool_calls"


@pytest.mark.live
@pytest.mark.docker
def test_live_smoke_two_instances_skipped_without_creds() -> None:
    """Placeholder acceptance hook for live smoke on 2 instances.

    Requires Docker + OPENAI_API_KEY + pullable SWE-bench images. Skips otherwise.
    Full live smoke is expensive; this documents the acceptance path.
    """
    import os

    from sweagent_lab.sandbox.docker import docker_available

    if not docker_available() or not os.environ.get("OPENAI_API_KEY"):
        pytest.skip("Docker and OPENAI_API_KEY required for live agent smoke")
    pytest.skip("Live 2-instance smoke not auto-run in CI; enable manually when ready")
