"""Pool per-seed metrics into a multi-seed summary."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from sweagent_lab.eval.metrics import bootstrap_ci
from sweagent_lab.eval.types import BootstrapCI, MetricsReport


@dataclass(frozen=True)
class SeedSummary:
    """One seed's headline numbers."""

    seed: int
    run_id: str
    config_hash: str
    n_instances: int
    n_resolved: int
    resolve_rate: float
    resolve_rate_ci: BootstrapCI
    cost_per_instance: float
    cost_per_resolved: float | None
    mean_llm_calls: float
    mean_wall_seconds: float
    termination_reasons: dict[str, int]


@dataclass(frozen=True)
class PooledSummary:
    """Pooled across seeds (instance-level pool for resolve rate)."""

    n_seeds: int
    n_instance_trials: int
    n_resolved: int
    resolve_rate: float
    resolve_rate_ci: BootstrapCI
    mean_cost_per_instance: float
    mean_cost_per_resolved: float | None
    mean_llm_calls: float
    mean_wall_seconds: float
    termination_reasons: dict[str, int]
    per_seed: list[SeedSummary]


def seed_summary(report: MetricsReport) -> SeedSummary:
    return SeedSummary(
        seed=report.seed,
        run_id=report.run_id,
        config_hash=report.config_hash,
        n_instances=report.n_instances,
        n_resolved=report.n_resolved,
        resolve_rate=report.resolve_rate,
        resolve_rate_ci=report.resolve_rate_ci,
        cost_per_instance=report.cost_per_instance,
        cost_per_resolved=report.cost_per_resolved,
        mean_llm_calls=report.mean_llm_calls,
        mean_wall_seconds=report.mean_wall_seconds,
        termination_reasons=dict(report.termination_reasons),
    )


def pool_reports(reports: list[MetricsReport]) -> PooledSummary:
    """Pool instance-level outcomes across seeds; bootstrap CI on pooled 0/1."""
    if not reports:
        empty_ci = bootstrap_ci([])
        return PooledSummary(
            n_seeds=0,
            n_instance_trials=0,
            n_resolved=0,
            resolve_rate=float("nan"),
            resolve_rate_ci=empty_ci,
            mean_cost_per_instance=float("nan"),
            mean_cost_per_resolved=None,
            mean_llm_calls=float("nan"),
            mean_wall_seconds=float("nan"),
            termination_reasons={},
            per_seed=[],
        )
    flags: list[float] = []
    costs: list[float] = []
    calls: list[float] = []
    walls: list[float] = []
    reasons: Counter[str] = Counter()
    n_resolved = 0
    for report in reports:
        for inst in report.instances:
            flags.append(1.0 if inst.resolved is True else 0.0)
            costs.append(inst.total_cost_usd)
            calls.append(float(inst.llm_calls))
            walls.append(inst.wall_seconds)
            if inst.resolved is True:
                n_resolved += 1
            reasons[inst.termination_reason or "unknown"] += 1
    n = len(flags)
    total_cost = sum(costs)
    ci = bootstrap_ci(flags)
    cost_per_resolved = (total_cost / n_resolved) if n_resolved else None
    return PooledSummary(
        n_seeds=len(reports),
        n_instance_trials=n,
        n_resolved=n_resolved,
        resolve_rate=(n_resolved / n) if n else float("nan"),
        resolve_rate_ci=ci,
        mean_cost_per_instance=(total_cost / n) if n else float("nan"),
        mean_cost_per_resolved=cost_per_resolved,
        mean_llm_calls=(sum(calls) / n) if n else float("nan"),
        mean_wall_seconds=(sum(walls) / n) if n else float("nan"),
        termination_reasons=dict(sorted(reasons.items())),
        per_seed=[seed_summary(r) for r in sorted(reports, key=lambda x: x.seed)],
    )
