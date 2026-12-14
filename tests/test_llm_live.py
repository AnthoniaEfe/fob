"""Optional live OpenAI smoke test."""

from __future__ import annotations

import os

import pytest

from sweagent_lab.config.models import ModelConfig
from sweagent_lab.llm.openai_client import OpenAILLMClient
from sweagent_lab.llm.settings import LLMClientSettings
from sweagent_lab.llm.types import ChatMessage


@pytest.mark.live
def test_live_openai_one_shot() -> None:
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        pytest.skip("OPENAI_API_KEY not set")
    client = OpenAILLMClient(
        ModelConfig(
            provider="openai",
            model_id=os.environ.get("OPENAI_SMOKE_MODEL", "gpt-4o-mini"),
            temperature=0.0,
            max_output_tokens=16,
            input_usd_per_1m_tokens=0.15,
            output_usd_per_1m_tokens=0.6,
        ),
        api_key=key,
        enable_cache=False,
        settings=LLMClientSettings(max_retries=1, timeout_seconds=30),
    )
    result = client.complete([ChatMessage(role="user", content="Reply with the word pong.")])
    assert result.usage.input_tokens > 0
    assert result.cost_usd >= 0
