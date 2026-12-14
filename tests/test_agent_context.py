"""Context compression preserves task messages."""

from sweagent_lab.agent.context import compress_messages, truncate_observation
from sweagent_lab.llm.types import ChatMessage


def test_truncate_observation_adds_marker() -> None:
    text = "abcdefghij" * 20
    out = truncate_observation(text, max_chars=40)
    assert "truncated" in out
    assert len(out) <= 40


def test_compress_keeps_system_and_task() -> None:
    messages = [
        ChatMessage(role="system", content="SYS"),
        ChatMessage(role="user", content="TASK"),
        ChatMessage(role="assistant", content=None, tool_calls=None),
        ChatMessage(role="tool", tool_call_id="1", content="x" * 100),
        ChatMessage(role="tool", tool_call_id="2", content="y" * 100),
        ChatMessage(role="tool", tool_call_id="3", content="z" * 100),
    ]
    out = compress_messages(messages, max_observation_chars=20, keep_recent_observations=1)
    assert out[0].content == "SYS"
    assert out[1].content == "TASK"
    assert out[3].content is not None and "truncated" in out[3].content
    assert out[5].content == "z" * 100
