"""OpenAI chat-completions client with cache, retry, and cost accounting."""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Protocol

from sweagent_lab.config.models import ModelConfig
from sweagent_lab.llm.cache import DiskCache, cache_key, canonical_cache_payload
from sweagent_lab.llm.pricing import compute_cost_usd
from sweagent_lab.llm.protocol import OnCallCallback
from sweagent_lab.llm.retry import RetryableError, call_with_retry
from sweagent_lab.llm.settings import LLMClientSettings
from sweagent_lab.llm.types import (
    ChatMessage,
    LLMResponse,
    TokenUsage,
    ToolCallRequest,
)


class ChatTransport(Protocol):
    """Minimal transport so tests can inject a flaky completer."""

    def create(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        temperature: float,
        max_tokens: int,
        tools: list[dict[str, object]] | None,
        tool_choice: str | dict[str, object] | None,
        timeout: float,
    ) -> Any: ...


class OpenAIChatTransport:
    """Thin wrapper around the official OpenAI SDK."""

    def __init__(self, api_key: str) -> None:
        try:
            from openai import OpenAI
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("openai package is required for OpenAILLMClient") from exc
        self._client = OpenAI(api_key=api_key)

    def create(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        temperature: float,
        max_tokens: int,
        tools: list[dict[str, object]] | None,
        tool_choice: str | dict[str, object] | None,
        timeout: float,
    ) -> Any:
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "timeout": timeout,
        }
        if tools is not None:
            kwargs["tools"] = tools
        if tool_choice is not None:
            kwargs["tool_choice"] = tool_choice
        try:
            return self._client.chat.completions.create(**kwargs)
        except Exception as exc:
            if _is_openai_retryable(exc):
                raise RetryableError(str(exc)) from exc
            raise


class OpenAILLMClient:
    """Cached, retried OpenAI chat client implementing ``LLMClient``."""

    def __init__(
        self,
        model: ModelConfig,
        *,
        api_key: str,
        settings: LLMClientSettings | None = None,
        cache_dir: Path | None = None,
        enable_cache: bool = True,
        transport: ChatTransport | None = None,
        sleeper: Callable[[float], None] | None = None,
        on_call: OnCallCallback | None = None,
    ) -> None:
        if model.provider != "openai":
            raise ValueError(f"OpenAILLMClient requires provider=openai, got {model.provider}")
        self._model = model
        self._settings = settings or LLMClientSettings()
        self._transport = transport or OpenAIChatTransport(api_key)
        self._sleeper = sleeper
        self._on_call = on_call
        self._cache = DiskCache(cache_dir) if enable_cache and cache_dir is not None else None

    def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        tools: list[dict[str, object]] | None = None,
        tool_choice: str | dict[str, object] | None = None,
    ) -> LLMResponse:
        msg_list = list(messages)
        payload = canonical_cache_payload(
            model_id=self._model.model_id,
            temperature=self._model.temperature,
            max_output_tokens=self._model.max_output_tokens,
            messages=msg_list,
            tools=tools,
            tool_choice=tool_choice,
        )
        key = cache_key(payload)
        if self._cache is not None:
            cached = self._cache.get(key)
            if cached is not None:
                hit = cached.model_copy(update={"cached": True})
                if self._on_call is not None:
                    self._on_call(hit)
                return hit

        started = time.perf_counter()

        def _call() -> Any:
            return self._transport.create(
                model=self._model.model_id,
                messages=[_message_to_openai(m) for m in msg_list],
                temperature=self._model.temperature,
                max_tokens=self._model.max_output_tokens,
                tools=tools,
                tool_choice=tool_choice,
                timeout=self._settings.timeout_seconds,
            )

        raw = call_with_retry(
            _call,
            settings=self._settings,
            sleeper=self._sleeper,
        )
        latency_ms = (time.perf_counter() - started) * 1000.0
        response = _parse_openai_response(raw, model=self._model, latency_ms=latency_ms)
        if self._cache is not None:
            # Store with cached=False; readers set True on hit.
            self._cache.set(key, response)
        if self._on_call is not None:
            self._on_call(response)
        return response


def _message_to_openai(message: ChatMessage) -> dict[str, Any]:
    payload: dict[str, Any] = {"role": message.role}
    if message.content is not None:
        payload["content"] = message.content
    if message.name is not None:
        payload["name"] = message.name
    if message.tool_call_id is not None:
        payload["tool_call_id"] = message.tool_call_id
    if message.tool_calls:
        payload["tool_calls"] = [
            {
                "id": tc.id,
                "type": "function",
                "function": {"name": tc.name, "arguments": tc.arguments},
            }
            for tc in message.tool_calls
        ]
    return payload


def _parse_openai_response(raw: Any, *, model: ModelConfig, latency_ms: float) -> LLMResponse:
    choice = raw.choices[0]
    message = choice.message
    tool_calls: list[ToolCallRequest] = []
    raw_tool_calls = getattr(message, "tool_calls", None) or []
    for tc in raw_tool_calls:
        tool_calls.append(
            ToolCallRequest(
                id=tc.id,
                name=tc.function.name,
                arguments=tc.function.arguments or "{}",
            )
        )
    content = message.content if isinstance(message.content, str) else None
    usage_obj = getattr(raw, "usage", None)
    input_tokens = int(getattr(usage_obj, "prompt_tokens", 0) or 0)
    output_tokens = int(getattr(usage_obj, "completion_tokens", 0) or 0)
    usage = TokenUsage(input_tokens=input_tokens, output_tokens=output_tokens)
    cost = compute_cost_usd(usage, model)
    assistant = ChatMessage(
        role="assistant",
        content=content,
        tool_calls=tool_calls or None,
    )
    return LLMResponse(
        message=assistant,
        tool_calls=tool_calls,
        usage=usage,
        cost_usd=cost,
        latency_ms=latency_ms,
        cached=False,
        finish_reason=getattr(choice, "finish_reason", None),
        raw=raw.model_dump() if hasattr(raw, "model_dump") else None,
    )


def _is_openai_retryable(exc: BaseException) -> bool:
    status = getattr(exc, "status_code", None)
    if status in {408, 409, 429, 500, 502, 503, 504}:
        return True
    name = type(exc).__name__.lower()
    return "timeout" in name or "rate" in name
