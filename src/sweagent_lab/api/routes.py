"""HTTP routes for runs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from sweagent_lab.api.schemas import (
    CreateRunRequest,
    InstanceTraceResponse,
    RunDetail,
    RunListResponse,
    RunSummary,
)
from sweagent_lab.api.store import RunJob, RunStore, metrics_to_model
from sweagent_lab.api.worker import BackgroundWorker
from sweagent_lab.config.hashing import config_hash
from sweagent_lab.data.subset import require_frozen_subset
from sweagent_lab.eval.gitinfo import current_git_sha
from sweagent_lab.tracing.protocol import RunStart, TraceRecorder

router = APIRouter()


def _store(request: Request) -> RunStore:
    store: RunStore = request.app.state.store
    return store


def _worker(request: Request) -> BackgroundWorker:
    worker: BackgroundWorker = request.app.state.worker
    return worker


def _recorder_factory(request: Request) -> Any:
    return request.app.state.recorder_factory


def _summary(job: RunJob) -> RunSummary:
    return RunSummary(
        run_id=job.run_id,
        status=job.status,
        config_hash=job.config_hash,
        experiment_name=job.experiment.name,
        seed=job.experiment.seed,
        mode=job.mode,
        error=job.error,
    )


@router.post("/runs", response_model=RunSummary, status_code=202)
def create_run(body: CreateRunRequest, request: Request) -> RunSummary:
    """Queue an evaluation run; returns immediately with ``status=queued``."""
    try:
        require_frozen_subset(body.config)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    cfg_hash = config_hash(body.config)
    instances_path: Path | None = None
    if body.instances_json is not None:
        instances_path = Path(body.instances_json)
        if not instances_path.is_file():
            raise HTTPException(
                status_code=422,
                detail=f"instances_json not found: {body.instances_json}",
            )

    recorder: TraceRecorder = _recorder_factory(request)()
    run_id = recorder.start_run(
        RunStart(
            config_hash=cfg_hash,
            experiment_name=body.config.name,
            prompt_version=body.config.prompt_version,
            model_id=body.config.model.model_id,
            seed=body.config.seed,
            git_sha=current_git_sha(),
            meta={"mode": body.mode, "source": "api"},
        )
    )
    job = RunJob(
        run_id=run_id,
        status="queued",
        config_hash=cfg_hash,
        experiment=body.config,
        mode=body.mode,
        instances_json=instances_path,
        max_workers=body.max_workers,
    )
    _store(request).add(job)
    _worker(request).enqueue(run_id)
    return _summary(job)


@router.get("/runs", response_model=RunListResponse)
def list_runs(request: Request) -> RunListResponse:
    """List submitted runs (newest last)."""
    jobs = _store(request).list_jobs()
    return RunListResponse(runs=[_summary(j) for j in jobs])


@router.get("/runs/{run_id}", response_model=RunDetail)
def get_run(run_id: str, request: Request) -> RunDetail:
    """Run status and aggregate metrics when completed."""
    job = _store(request).get(run_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"unknown run_id: {run_id}")
    metrics = metrics_to_model(job.metrics) if job.metrics is not None else None
    instance_ids = list(job.experiment.dataset.instance_ids)
    return RunDetail(
        run_id=job.run_id,
        status=job.status,
        config_hash=job.config_hash,
        experiment_name=job.experiment.name,
        seed=job.experiment.seed,
        mode=job.mode,
        error=job.error,
        metrics=metrics,
        instance_ids=instance_ids,
    )


@router.get(
    "/runs/{run_id}/instances/{instance_id}",
    response_model=InstanceTraceResponse,
)
def get_instance_trace(run_id: str, instance_id: str, request: Request) -> InstanceTraceResponse:
    """Full reconstructable trace for one instance."""
    job = _store(request).get(run_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"unknown run_id: {run_id}")
    recorder: TraceRecorder = _recorder_factory(request)()
    try:
        rebuilt = recorder.reconstruct(run_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    match = next(
        (row for row in rebuilt.instances if str(row.get("instance_id")) == instance_id),
        None,
    )
    if match is None:
        raise HTTPException(
            status_code=404,
            detail=f"instance_id {instance_id!r} not found on run {run_id}",
        )
    resolved = match.get("resolved")
    resolved_bool: bool | None
    if resolved is None:
        resolved_bool = None
    else:
        resolved_bool = bool(resolved)
    return InstanceTraceResponse(
        run_id=run_id,
        instance_id=instance_id,
        run_instance_id=str(match["run_instance_id"]),
        status=str(match.get("status") or ""),
        termination_reason=(
            None if match.get("termination_reason") is None else str(match["termination_reason"])
        ),
        patch=None if match.get("patch") is None else str(match["patch"]),
        steps=int(match.get("steps") or 0),
        llm_calls=int(match.get("llm_calls") or 0),
        total_cost_usd=float(match.get("total_cost_usd") or 0.0),
        wall_seconds=float(match.get("wall_seconds") or 0.0),
        error=None if match.get("error") is None else str(match["error"]),
        resolved=resolved_bool,
        steps_detail=list(match.get("steps_detail") or []),
        llm_calls_detail=list(match.get("llm_calls_detail") or []),
        tool_calls_detail=list(match.get("tool_calls_detail") or []),
    )


@router.get("/health")
def health() -> dict[str, str]:
    """Liveness probe."""
    return {"status": "ok"}
