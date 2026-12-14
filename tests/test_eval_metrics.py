"""Unit tests for metrics and bootstrap CIs."""

from __future__ import annotations

from sweagent_lab.eval.metrics import bootstrap_ci, compute_metrics
from sweagent_lab.eval.types import InstanceRunRecord


def _rec(
    iid: str,
    *,
    resolved: bool,
    cost: float = 0.1,
    calls: int = 2,
    reason: str = "submit",
) -> InstanceRunRecord:
    return InstanceRunRecord(
        instance_id=iid,
        run_instance_id=f"ri-{iid}",
        status="completed",
        termination_reason=reason,
        patch="diff",
        steps=calls,
        llm_calls=calls,
        total_cost_usd=cost,
        wall_seconds=1.5,
        input_tokens=10,
        output_tokens=5,
        error=None,
        resolved=resolved,
    )


def test_bootstrap_ci_deterministic() -> None:
    a = bootstrap_ci([1.0, 0.0, 1.0, 0.0], n_resamples=500, seed=0)
    b = bootstrap_ci([1.0, 0.0, 1.0, 0.0], n_resamples=500, seed=0)
    assert a == b
    assert abs(a.estimate - 0.5) < 1e-9
    assert a.low <= a.estimate <= a.high


def test_compute_metrics_resolve_and_cost() -> None:
    instances = [
        _rec("a", resolved=True, cost=0.2),
        _rec("b", resolved=False, cost=0.1, reason="max_steps"),
        _rec("c", resolved=True, cost=0.3),
    ]
    report = compute_metrics(
        run_id="r1",
        config_hash="sha256:abc",
        experiment_name="t",
        seed=0,
        instances=instances,
        bootstrap_resamples=200,
        bootstrap_seed=0,
    )
    assert report.n_instances == 3
    assert report.n_resolved == 2
    assert abs(report.resolve_rate - 2 / 3) < 1e-9
    assert abs(report.cost_per_instance - 0.2) < 1e-9
    assert report.cost_per_resolved is not None
    assert abs(report.cost_per_resolved - 0.3) < 1e-9
    assert report.termination_reasons["submit"] == 2
    assert report.termination_reasons["max_steps"] == 1
