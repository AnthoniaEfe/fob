"""SharedBudget charge / refuse behavior."""

from __future__ import annotations

from sweagent_lab.config.models import BudgetConfig
from sweagent_lab.orchestration.budget import SharedBudget


def test_from_and_to_budget_config_roundtrip() -> None:
    cfg = BudgetConfig(max_steps=10, max_usd=1.5, max_wall_seconds=60)
    ledger = SharedBudget.from_budget_config(cfg)
    back = ledger.to_budget_config()
    assert back.max_steps == 10
    assert back.max_usd == 1.5
    assert back.max_wall_seconds == 60


def test_charge_usd_and_steps() -> None:
    ledger = SharedBudget(max_steps=3, max_usd=1.0, max_wall_seconds=10)
    assert ledger.charge_usd(0.4)
    assert ledger.charge_step(1)
    assert abs(ledger.remaining_usd() - 0.6) < 1e-9
    assert ledger.remaining_steps() == 2
    assert not ledger.charge_usd(0.7)
    assert ledger.exhausted_reason() == "max_cost"
    # Refuse reason sticks until the run ends (do not overwrite with max_steps).
    assert not ledger.charge_step(5)
    assert ledger.exhausted_reason() == "max_cost"


def test_record_usage_sync() -> None:
    ledger = SharedBudget(max_steps=10, max_usd=5.0, max_wall_seconds=100)
    ledger.record_usage(steps=4, cost_usd=0.25, wall_seconds=12.0)
    assert ledger.steps_used == 4
    assert abs(ledger.usd_used - 0.25) < 1e-9
    assert abs(ledger.wall_seconds_used - 12.0) < 1e-9


def test_charge_tokens_and_sticky_refuse() -> None:
    ledger = SharedBudget(max_steps=2, max_usd=1.0, max_wall_seconds=10)
    ledger.charge_tokens(100)
    assert ledger.tokens_used == 100
    assert not ledger.charge_usd(2.0)
    assert ledger.exhausted_reason() == "max_cost"
    assert not ledger.charge_step(1)
    assert ledger.exhausted_reason() == "max_cost"
