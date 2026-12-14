"""Retry / backoff unit tests with injectable sleeper."""

from __future__ import annotations

import pytest

from sweagent_lab.config.models import ModelConfig
from sweagent_lab.llm.openai_client import OpenAILLMClient
from sweagent_lab.llm.retry import RetryableError, call_with_retry
from sweagent_lab.llm.settings import LLMClientSettings
from sweagent_lab.llm.types import ChatMessage


class _FakeMessage:
    def __init__(self, content: str) -> None:
        self.content = content
        self.tool_calls = None


class _FakeChoice:
    def __init__(self, content: str) -> None:
        self.message = _FakeMessage(content)
        self.finish_reason = "stop"


class _FakeUsage:
    prompt_tokens = 1
    completion_tokens = 1


class _FakeRaw:
    def __init__(self, content: str) -> None:
        self.choices = [_FakeChoice(content)]
        self.usage = _FakeUsage()

    def model_dump(self) -> dict[str, object]:
        return {"ok": True}


class _FlakyTransport:
    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.calls = 0

    def create(self, **_kwargs: object) -> object:
        self.calls += 1
        if self.calls <= self.failures:
            raise RetryableError("transient")
        return _FakeRaw("ok")


def _model() -> ModelConfig:
    return ModelConfig(
        provider="openai",
        model_id="gpt-test",
        temperature=0.0,
        max_output_tokens=16,
        input_usd_per_1m_tokens=1.0,
        output_usd_per_1m_tokens=1.0,
    )


def test_call_with_retry_succeeds_after_failures() -> None:
    sleeps: list[float] = []
    state = {"n": 0}

    def fn() -> str:
        state["n"] += 1
        if state["n"] < 3:
            raise RetryableError("no")
        return "done"

    result = call_with_retry(
        fn,
        settings=LLMClientSettings(max_retries=3, backoff_base_seconds=0.5, backoff_cap_seconds=8),
        sleeper=sleeps.append,
    )
    assert result == "done"
    assert state["n"] == 3
    assert sleeps == [0.5, 1.0]


def test_non_retryable_fails_immediately() -> None:
    calls = {"n": 0}

    def fn() -> str:
        calls["n"] += 1
        raise ValueError("bad request")

    with pytest.raises(ValueError, match="bad request"):
        call_with_retry(
            fn,
            settings=LLMClientSettings(max_retries=3),
            sleeper=lambda _d: None,
        )
    assert calls["n"] == 1


def test_openai_client_retries_flaky_transport() -> None:
    transport = _FlakyTransport(failures=2)
    client = OpenAILLMClient(
        _model(),
        api_key="k",
        enable_cache=False,
        transport=transport,
        sleeper=lambda _d: None,
        settings=LLMClientSettings(max_retries=3, backoff_base_seconds=0.1),
    )
    result = client.complete([ChatMessage(role="user", content="x")])
    assert result.message.content == "ok"
    assert transport.calls == 3
