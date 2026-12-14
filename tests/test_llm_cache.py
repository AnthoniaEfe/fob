"""Disk cache hit/miss tests."""

from pathlib import Path

from sweagent_lab.config.models import ModelConfig
from sweagent_lab.llm.cache import DiskCache, cache_key, canonical_cache_payload
from sweagent_lab.llm.openai_client import OpenAILLMClient
from sweagent_lab.llm.settings import LLMClientSettings
from sweagent_lab.llm.types import ChatMessage, LLMResponse, TokenUsage, ToolCallRequest


class _FakeFn:
    def __init__(self, name: str, arguments: str) -> None:
        self.name = name
        self.arguments = arguments


class _FakeToolCall:
    def __init__(self, id: str, name: str, arguments: str) -> None:
        self.id = id
        self.function = _FakeFn(name, arguments)


class _FakeMessage:
    def __init__(self, content: str | None, tool_calls: list[_FakeToolCall] | None = None) -> None:
        self.content = content
        self.tool_calls = tool_calls


class _FakeChoice:
    def __init__(self, message: _FakeMessage) -> None:
        self.message = message
        self.finish_reason = "stop"


class _FakeUsage:
    def __init__(self, prompt_tokens: int, completion_tokens: int) -> None:
        self.prompt_tokens = prompt_tokens
        self.completion_tokens = completion_tokens


class _FakeRaw:
    def __init__(
        self,
        content: str | None,
        prompt_tokens: int,
        completion_tokens: int,
        tool_calls: list[_FakeToolCall] | None = None,
    ) -> None:
        self.choices = [_FakeChoice(_FakeMessage(content, tool_calls))]
        self.usage = _FakeUsage(prompt_tokens, completion_tokens)

    def model_dump(self) -> dict[str, object]:
        return {"content": self.choices[0].message.content}


class _StaticTransport:
    def __init__(self) -> None:
        self.calls = 0

    def create(self, **_kwargs: object) -> object:
        self.calls += 1
        return _FakeRaw(content="hello", prompt_tokens=10, completion_tokens=5)


def _model() -> ModelConfig:
    return ModelConfig(
        provider="openai",
        model_id="gpt-test",
        temperature=0.0,
        max_output_tokens=64,
        input_usd_per_1m_tokens=1.0,
        output_usd_per_1m_tokens=2.0,
    )


def test_cache_miss_then_hit(tmp_path: Path) -> None:
    transport = _StaticTransport()
    client = OpenAILLMClient(
        _model(),
        api_key="test-key",
        cache_dir=tmp_path / "llm",
        enable_cache=True,
        transport=transport,
        sleeper=lambda _d: None,
        settings=LLMClientSettings(max_retries=0),
    )
    messages = [ChatMessage(role="user", content="hi")]
    first = client.complete(messages)
    assert first.cached is False
    assert transport.calls == 1
    assert first.message.content == "hello"
    expected = (10 / 1_000_000.0) * 1.0 + (5 / 1_000_000.0) * 2.0
    assert abs(first.cost_usd - expected) < 1e-15

    second = client.complete(messages)
    assert second.cached is True
    assert transport.calls == 1
    assert second.message.content == "hello"


def test_cache_key_changes_with_message(tmp_path: Path) -> None:
    a = canonical_cache_payload(
        model_id="m",
        temperature=0.0,
        max_output_tokens=10,
        messages=[ChatMessage(role="user", content="a")],
        tools=None,
        tool_choice=None,
    )
    b = canonical_cache_payload(
        model_id="m",
        temperature=0.0,
        max_output_tokens=10,
        messages=[ChatMessage(role="user", content="b")],
        tools=None,
        tool_choice=None,
    )
    assert cache_key(a) != cache_key(b)
    cache = DiskCache(tmp_path)
    response = LLMResponse(
        message=ChatMessage(role="assistant", content="x"),
        usage=TokenUsage(input_tokens=1, output_tokens=1),
        cost_usd=0.0,
        latency_ms=1.0,
    )
    cache.set(cache_key(a), response)
    assert cache.get(cache_key(a)) is not None
    assert cache.get(cache_key(b)) is None


def test_tool_call_parsing_via_transport(tmp_path: Path) -> None:
    class _ToolTransport:
        def create(self, **_kwargs: object) -> object:
            return _FakeRaw(
                content="",
                prompt_tokens=1,
                completion_tokens=1,
                tool_calls=[_FakeToolCall("1", "read_file", '{"path":"a.py"}')],
            )

    client = OpenAILLMClient(
        _model(),
        api_key="k",
        cache_dir=tmp_path / "c",
        transport=_ToolTransport(),
        sleeper=lambda _d: None,
        settings=LLMClientSettings(max_retries=0),
    )
    result = client.complete([ChatMessage(role="user", content="go")])
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0] == ToolCallRequest(
        id="1", name="read_file", arguments='{"path":"a.py"}'
    )
