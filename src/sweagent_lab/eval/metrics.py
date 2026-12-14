"""Aggregate eval metrics with percentile bootstrap CIs."""

from __future__ import annotations

import math
import random
from collections import Counter
from collections.abc import Sequence

from sweagent_lab.eval.types import (
    BootstrapCI,
    InstanceRunRecord,
    MetricsReport,
)

# Fixed defaults for reproducibility (documented in reports).
DEFAULT_BOOTSTRAP_RESAMPLES = 10_000
DEFAULT_BOOTSTRAP_SEED = 0
DEFAULT_CI_LEVEL = 0.95


def _percentile(sorted_vals: list[float], p: float) -> float:
    """Linear interpolation percentile; ``p`` in [0, 100]."""
    if not sorted_vals:
        return float("nan")
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    k = (len(sorted_vals) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return sorted_vals[int(k)]
    return sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f)


def _median(values: Sequence[float]) -> float:
    if not values:
        return float("nan")
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return float(ordered[mid])
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def bootstrap_ci(
    values: Sequence[float],
    *,
    n_resamples: int = DEFAULT_BOOTSTRAP_RESAMPLES,
    seed: int = DEFAULT_BOOTSTRAP_SEED,
    ci_level: float = DEFAULT_CI_LEVEL,
    statistic: str = "mean",
) -> BootstrapCI:
    """Percentile bootstrap CI for mean or rate (mean of 0/1)."""
    vals = [float(v) for v in values]
    if not vals:
        return BootstrapCI(
            estimate=float("nan"),
            low=float("nan"),
            high=float("nan"),
            n_resamples=n_resamples,
            seed=seed,
        )
    estimate = sum(vals) / len(vals)
    rng = random.Random(seed)
    samples: list[float] = []
    n = len(vals)
    for _ in range(n_resamples):
        draw = [vals[rng.randrange(n)] for _ in range(n)]
        samples.append(sum(draw) / n)
    samples.sort()
    alpha = (1.0 - ci_level) / 2.0
    low = _percentile(samples, alpha * 100.0)
    high = _percentile(samples, (1.0 - alpha) * 100.0)
    del statistic  # mean only for M7; kept for call-site clarity
    return BootstrapCI(
        estimate=estimate,
        low=low,
        high=high,
        n_resamples=n_resamples,
        seed=seed,
    )


def compute_metrics(
    *,
    run_id: str,
    config_hash: str,
    experiment_name: str,
    seed: int,
    instances: list[InstanceRunRecord],
    bootstrap_resamples: int = DEFAULT_BOOTSTRAP_RESAMPLES,
    bootstrap_seed: int = DEFAULT_BOOTSTRAP_SEED,
) -> MetricsReport:
    """Compute resolve rate, costs, call/token/wall summaries, and CIs."""
    n = len(instances)
    # Missing harness labels count as unresolved for the rate denominator.
    resolved_for_rate = [1.0 if i.resolved is True else 0.0 for i in instances]
    n_resolved = sum(1 for i in instances if i.resolved is True)
    resolve_rate = (n_resolved / n) if n else float("nan")
    resolve_ci = bootstrap_ci(
        resolved_for_rate,
        n_resamples=bootstrap_resamples,
        seed=bootstrap_seed,
    )
    total_cost = sum(i.total_cost_usd for i in instances)
    cost_per = (total_cost / n) if n else float("nan")
    cost_per_resolved = (total_cost / n_resolved) if n_resolved else None
    calls = [float(i.llm_calls) for i in instances]
    walls = [float(i.wall_seconds) for i in instances]
    in_tok = [float(i.input_tokens) for i in instances]
    out_tok = [float(i.output_tokens) for i in instances]
    reasons = Counter((i.termination_reason or "unknown") for i in instances)
    return MetricsReport(
        run_id=run_id,
        config_hash=config_hash,
        experiment_name=experiment_name,
        seed=seed,
        n_instances=n,
        n_resolved=n_resolved,
        resolve_rate=resolve_rate,
        resolve_rate_ci=resolve_ci,
        cost_per_instance=cost_per,
        cost_per_resolved=cost_per_resolved,
        mean_llm_calls=(sum(calls) / n) if n else float("nan"),
        median_llm_calls=_median(calls),
        mean_input_tokens=(sum(in_tok) / n) if n else float("nan"),
        mean_output_tokens=(sum(out_tok) / n) if n else float("nan"),
        mean_wall_seconds=(sum(walls) / n) if n else float("nan"),
        median_wall_seconds=_median(walls),
        termination_reasons=dict(sorted(reasons.items())),
        instances=instances,
    )
