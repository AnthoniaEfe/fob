"""In-memory registry of API-submitted runs."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from pathlib import Path

from sweagent_lab.api.schemas import BootstrapCIModel, MetricsModel, RunStatus
from sweagent_lab.config.models import ExperimentConfig
from sweagent_lab.eval.types import EvalMode, MetricsReport


@dataclass
class RunJob:
    """One submitted evaluation job."""

    run_id: str
    status: RunStatus
    config_hash: str
    experiment: ExperimentConfig
    mode: EvalMode
    instances_json: Path | None = None
    max_workers: int | None = None
    error: str | None = None
    metrics: MetricsReport | None = None


@dataclass
class RunStore:
    """Thread-safe map of run_id → job."""

    _jobs: dict[str, RunJob] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def add(self, job: RunJob) -> None:
        with self._lock:
            self._jobs[job.run_id] = job

    def get(self, run_id: str) -> RunJob | None:
        with self._lock:
            return self._jobs.get(run_id)

    def list_jobs(self) -> list[RunJob]:
        with self._lock:
            return list(self._jobs.values())

    def set_status(self, run_id: str, status: RunStatus, *, error: str | None = None) -> None:
        with self._lock:
            job = self._jobs[run_id]
            job.status = status
            if error is not None:
                job.error = error

    def set_metrics(self, run_id: str, metrics: MetricsReport) -> None:
        with self._lock:
            job = self._jobs[run_id]
            job.metrics = metrics
            job.status = "completed"
            job.error = None


def metrics_to_model(report: MetricsReport) -> MetricsModel:
    """Convert dataclass metrics to the API response model."""
    ci = report.resolve_rate_ci
    return MetricsModel(
        n_instances=report.n_instances,
        n_resolved=report.n_resolved,
        resolve_rate=report.resolve_rate,
        resolve_rate_ci=BootstrapCIModel(
            estimate=ci.estimate,
            low=ci.low,
            high=ci.high,
            n_resamples=ci.n_resamples,
            seed=ci.seed,
        ),
        cost_per_instance=report.cost_per_instance,
        cost_per_resolved=report.cost_per_resolved,
        mean_llm_calls=report.mean_llm_calls,
        median_llm_calls=report.median_llm_calls,
        mean_input_tokens=report.mean_input_tokens,
        mean_output_tokens=report.mean_output_tokens,
        mean_wall_seconds=report.mean_wall_seconds,
        median_wall_seconds=report.median_wall_seconds,
        termination_reasons=dict(report.termination_reasons),
    )
