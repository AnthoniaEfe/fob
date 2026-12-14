"""Cost accounting unit tests."""

from sweagent_lab.config.models import ModelConfig
from sweagent_lab.llm.pricing import compute_cost_usd
from sweagent_lab.llm.types import TokenUsage


def test_compute_cost_usd() -> None:
    model = ModelConfig(
        provider="openai",
        model_id="gpt-test",
        temperature=0.0,
        max_output_tokens=128,
        input_usd_per_1m_tokens=1.0,
        output_usd_per_1m_tokens=2.0,
    )
    usage = TokenUsage(input_tokens=1_000_000, output_tokens=500_000)
    assert compute_cost_usd(usage, model) == 2.0  # 1.0 + 1.0


def test_compute_cost_usd_zero_tokens() -> None:
    model = ModelConfig(
        provider="openai",
        model_id="gpt-test",
        temperature=0.0,
        max_output_tokens=128,
        input_usd_per_1m_tokens=5.0,
        output_usd_per_1m_tokens=15.0,
    )
    assert compute_cost_usd(TokenUsage(input_tokens=0, output_tokens=0), model) == 0.0
