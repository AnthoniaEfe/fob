"""LLM factory provider gating."""

from pathlib import Path

import pytest
from pydantic import SecretStr

from sweagent_lab.config.models import ExperimentConfig, RuntimeConfig
from sweagent_lab.llm.factory import build_llm_client


def _cfg(provider: str) -> ExperimentConfig:
    return ExperimentConfig.model_validate(
        {
            "schema_version": 1,
            "name": "t",
            "seed": 0,
            "model": {
                "provider": provider,
                "model_id": "m",
                "temperature": 0.0,
                "max_output_tokens": 8,
                "input_usd_per_1m_tokens": 1.0,
                "output_usd_per_1m_tokens": 1.0,
            },
            "prompt_version": "react_v1",
            "dataset": {"name": "swebench_lite", "subset_seed": 0, "instance_ids": ["a"]},
            "budget": {"max_steps": 1, "max_usd": 1.0, "max_wall_seconds": 1},
        }
    )


def test_gemini_not_implemented(tmp_path: Path) -> None:
    runtime = RuntimeConfig(
        openai_api_key=SecretStr("k"),
        cache_dir=tmp_path / "c",
        output_dir=tmp_path / "o",
    )
    with pytest.raises(NotImplementedError, match="gemini"):
        build_llm_client(_cfg("gemini"), runtime)


def test_openai_requires_api_key(tmp_path: Path) -> None:
    runtime = RuntimeConfig(
        openai_api_key=None,
        cache_dir=tmp_path / "c",
        output_dir=tmp_path / "o",
    )
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        build_llm_client(_cfg("openai"), runtime)
