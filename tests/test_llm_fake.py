"""FakeLLMClient scripting tests."""

import pytest

from sweagent_lab.llm.fake import FakeLLMClient
from sweagent_lab.llm.types import ChatMessage, LLMResponse, TokenUsage, ToolCallRequest


def _text(content: str) -> LLMResponse:
    return LLMResponse(
        message=ChatMessage(role="assistant", content=content),
        usage=TokenUsage(input_tokens=1, output_tokens=1),
        cost_usd=0.0,
        latency_ms=0.0,
    )


def test_scripted_sequence_and_tool_calls() -> None:
    tool = ToolCallRequest(id="c1", name="submit", arguments="{}")
    with_tools = LLMResponse(
        message=ChatMessage(role="assistant", content=None, tool_calls=[tool]),
        tool_calls=[tool],
        usage=TokenUsage(input_tokens=2, output_tokens=3),
        cost_usd=0.01,
        latency_ms=1.0,
    )
    client = FakeLLMClient([_text("one"), with_tools])
    first = client.complete([ChatMessage(role="user", content="a")])
    assert first.message.content == "one"
    second = client.complete([ChatMessage(role="user", content="b")])
    assert second.tool_calls[0].name == "submit"
    assert len(client.calls) == 2


def test_callable_script_item() -> None:
    client = FakeLLMClient(
        [lambda msgs: _text(f"echo:{msgs[-1].content}")],
    )
    result = client.complete([ChatMessage(role="user", content="hi")])
    assert result.message.content == "echo:hi"


def test_exhaustion_raises() -> None:
    client = FakeLLMClient([_text("only")])
    client.complete([ChatMessage(role="user", content="1")])
    with pytest.raises(RuntimeError, match="exhausted"):
        client.complete([ChatMessage(role="user", content="2")])
