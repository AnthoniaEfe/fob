"""Build an LLMClient from experiment + runtime config."""

from __future__ import annotations

from pathlib import Path

from sweagent_lab.config.models import ExperimentConfig, RuntimeConfig
from sweagent_lab.llm.openai_client import OpenAILLMClient
from sweagent_lab.llm.protocol import LLMClient, OnCallCallback
from sweagent_lab.llm.settings import LLMClientSettings


def build_llm_client(
    experiment: ExperimentConfig,
    runtime: RuntimeConfig,
    *,
    settings: LLMClientSettings | None = None,
    enable_cache: bool = True,
    on_call: OnCallCallback | None = None,
) -> LLMClient:
    """Construct the configured provider client.

    Only ``openai`` is implemented in M4. Gemini/Anthropic raise NotImplementedError.
    """
    provider = experiment.model.provider
    if provider == "openai":
        key = runtime.openai_api_key
        if key is None:
            raise ValueError("OPENAI_API_KEY is required for provider=openai")
        cache_dir: Path | None = runtime.cache_dir / "llm" if enable_cache else None
        return OpenAILLMClient(
            experiment.model,
            api_key=key.get_secret_value(),
            settings=settings,
            cache_dir=cache_dir,
            enable_cache=enable_cache,
            on_call=on_call,
        )
    if provider in {"gemini", "anthropic"}:
        raise NotImplementedError(
            f"provider {provider!r} is not implemented in M4; use openai or FakeLLMClient"
        )
    raise ValueError(f"unknown provider: {provider}")
