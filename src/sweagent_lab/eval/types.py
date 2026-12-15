"""Shared types for evaluation runs and metrics."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

EvalMode = Literal["live", "offline"]


@dataclass(frozen=True)
class Prediction:
    """One SWE-bench prediction row."""

    instance_id: str
    model_name_or_path: str
    model_patch: str

    def to_dict(self) -> dict[str, str]:
        return {
            "instance_id": self.instance_id,
            "model_name_or_path": self.model_name_or_path,
            "model_patch": self.model_patch,
        }


@dataclass(frozen=True)
class HarnessInstanceResult:
    """Harness outcome for one instance.

    ``resolved`` is set only by the official SWE-bench harness. Offline /
    unlabeled backends leave it ``None`` so metrics never treat smoke scores
    as research resolve labels.
    """

    instance_id: str
    resolved: bool | None
    harness_log: str
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class InstanceRunRecord:
    """Agent + eval outcome for one instance (in-memory / report)."""

    instance_id: str
    run_instance_id: str
    status: str
    termination_reason: str | None
    patch: str
    steps: int
    llm_calls: int
    total_cost_usd: float
    wall_seconds: float
    input_tokens: int
    output_tokens: int
    error: str | None
    resolved: bool | None
    harness_log: str | None = None


@dataclass(frozen=True)
class BootstrapCI:
    """Percentile bootstrap confidence interval."""

    estimate: float
    low: float
    high: float
    n_resamples: int
    seed: int


@dataclass(frozen=True)
class MetricsReport:
    """Aggregated metrics for one eval run."""

    run_id: str
    config_hash: str
    experiment_name: str
    seed: int
    n_instances: int
    n_resolved: int
    resolve_rate: float
    resolve_rate_ci: BootstrapCI
    cost_per_instance: float
    cost_per_resolved: float | None
    mean_llm_calls: float
    median_llm_calls: float
    mean_input_tokens: float
    mean_output_tokens: float
    mean_wall_seconds: float
    median_wall_seconds: float
    termination_reasons: dict[str, int]
    instances: list[InstanceRunRecord]
