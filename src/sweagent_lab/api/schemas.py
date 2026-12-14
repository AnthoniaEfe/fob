"""Pydantic request/response models for the HTTP API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from sweagent_lab.config.models import ExperimentConfig
from sweagent_lab.eval.types import EvalMode

RunStatus = Literal["queued", "running", "completed", "failed"]


class CreateRunRequest(BaseModel):
    """Submit an experiment config for background evaluation."""

    model_config = ConfigDict(extra="forbid")

    config: ExperimentConfig
    mode: EvalMode = "offline"
    instances_json: str | None = Field(
        default=None,
        description="Optional path to fixture JSON rows (offline / tests).",
    )
    max_workers: int | None = Field(default=None, ge=1)


class RunSummary(BaseModel):
    """List/detail header for a run."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    status: RunStatus
    config_hash: str
    experiment_name: str
    seed: int
    mode: EvalMode
    error: str | None = None


class BootstrapCIModel(BaseModel):
    """Bootstrap CI in API responses."""

    model_config = ConfigDict(extra="forbid")

    estimate: float
    low: float
    high: float
    n_resamples: int
    seed: int


class MetricsModel(BaseModel):
    """Aggregate metrics exposed on GET /runs/{id}."""

    model_config = ConfigDict(extra="forbid")

    n_instances: int
    n_resolved: int
    resolve_rate: float
    resolve_rate_ci: BootstrapCIModel
    cost_per_instance: float
    cost_per_resolved: float | None
    mean_llm_calls: float
    median_llm_calls: float
    mean_input_tokens: float
    mean_output_tokens: float
    mean_wall_seconds: float
    median_wall_seconds: float
    termination_reasons: dict[str, int]


class RunDetail(RunSummary):
    """Run status plus optional aggregate metrics."""

    metrics: MetricsModel | None = None
    instance_ids: list[str] = Field(default_factory=list)


class RunListResponse(BaseModel):
    """GET /runs payload."""

    model_config = ConfigDict(extra="forbid")

    runs: list[RunSummary]


class InstanceTraceResponse(BaseModel):
    """GET /runs/{id}/instances/{iid} — reconstructable instance trace."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    instance_id: str
    run_instance_id: str
    status: str
    termination_reason: str | None = None
    patch: str | None = None
    steps: int = 0
    llm_calls: int = 0
    total_cost_usd: float = 0.0
    wall_seconds: float = 0.0
    error: str | None = None
    resolved: bool | None = None
    steps_detail: list[dict[str, Any]] = Field(default_factory=list)
    llm_calls_detail: list[dict[str, Any]] = Field(default_factory=list)
    tool_calls_detail: list[dict[str, Any]] = Field(default_factory=list)
