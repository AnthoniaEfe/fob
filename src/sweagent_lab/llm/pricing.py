"""USD cost accounting from token usage."""

from __future__ import annotations

from sweagent_lab.config.models import ModelConfig
from sweagent_lab.llm.types import TokenUsage


def compute_cost_usd(usage: TokenUsage, model: ModelConfig) -> float:
    """Return USD cost for ``usage`` at the model's per-1M-token rates."""
    input_cost = (usage.input_tokens / 1_000_000.0) * model.input_usd_per_1m_tokens
    output_cost = (usage.output_tokens / 1_000_000.0) * model.output_usd_per_1m_tokens
    return input_cost + output_cost
