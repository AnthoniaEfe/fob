"""M8: FastAPI submit + inspect runs over HTTP."""

from __future__ import annotations

import time
from collections.abc import Generator
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from sweagent_lab.api.app import create_app
from sweagent_lab.api.store import RunStore
from sweagent_lab.api.worker import BackgroundWorker
from sweagent_lab.config.loader import load_experiment
from sweagent_lab.config.models import RuntimeConfig
from sweagent_lab.tracing.jsonl import JsonlTraceRecorder


@pytest.fixture
def api_env(tmp_path: Path) -> Generator[tuple[TestClient, Path], None, None]:
    runtime = RuntimeConfig(
        openai_api_key=None,
        cache_dir=tmp_path / "cache",
        output_dir=tmp_path / "outputs",
        parallelism=1,
    )
    recorder = JsonlTraceRecorder(tmp_path / "traces")
    store = RunStore()
    worker = BackgroundWorker(
        store=store,
        runtime=runtime,
        recorder_factory=lambda: recorder,
    )
    app = create_app(
        runtime=runtime,
        store=store,
        recorder_factory=lambda: recorder,
        worker=worker,
        start_worker=True,
    )
    with TestClient(app) as client:
        yield client, tmp_path


def _pilot_config_two() -> dict[str, object]:
    cfg = load_experiment(Path("configs/experiments/baseline_v1.yaml"))
    slim = cfg.model_copy(
        update={
            "name": "api_pilot",
            "dataset": cfg.dataset.model_copy(
                update={"instance_ids": ["pilot__alpha-1", "pilot__beta-2"]}
            ),
        }
    )
    return slim.model_dump(mode="json")


def _wait_completed(client: TestClient, run_id: str, *, timeout: float = 60.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last: dict[str, Any] = {}
    while time.monotonic() < deadline:
        resp = client.get(f"/runs/{run_id}")
        assert resp.status_code == 200
        last = cast(dict[str, Any], resp.json())
        if last["status"] in {"completed", "failed"}:
            return last
        time.sleep(0.05)
    raise AssertionError(f"run {run_id} did not finish: {last}")


def test_openapi_available(api_env: tuple[TestClient, Path]) -> None:
    client, _ = api_env
    resp = client.get("/openapi.json")
    assert resp.status_code == 200
    spec = resp.json()
    assert "/runs" in spec["paths"]
    assert "/runs/{run_id}" in spec["paths"]
    assert "/runs/{run_id}/instances/{instance_id}" in spec["paths"]


def test_submit_list_inspect_run(api_env: tuple[TestClient, Path]) -> None:
    client, _ = api_env
    create = client.post(
        "/runs",
        json={
            "config": _pilot_config_two(),
            "mode": "offline",
            "instances_json": "tests/fixtures/pilot_5.json",
            "max_workers": 1,
        },
    )
    assert create.status_code == 202, create.text
    body = create.json()
    run_id = body["run_id"]
    assert body["status"] == "queued"
    assert body["config_hash"].startswith("sha256:")

    listed = client.get("/runs")
    assert listed.status_code == 200
    runs = listed.json()["runs"]
    assert any(r["run_id"] == run_id for r in runs)

    detail = _wait_completed(client, run_id)
    assert detail["status"] == "completed", detail.get("error")
    metrics = cast(dict[str, Any], detail["metrics"])
    assert metrics["n_instances"] == 2
    assert metrics["n_resolved"] == 0
    assert abs(float(metrics["resolve_rate"]) - 0.0) < 1e-9
    assert detail["instance_ids"] == ["pilot__alpha-1", "pilot__beta-2"]

    trace = client.get(f"/runs/{run_id}/instances/pilot__alpha-1")
    assert trace.status_code == 200, trace.text
    tbody = cast(dict[str, Any], trace.json())
    assert tbody["instance_id"] == "pilot__alpha-1"
    assert tbody["termination_reason"] == "submit"
    assert tbody["resolved"] is None
    assert len(cast(list[Any], tbody["llm_calls_detail"])) >= 1
    assert len(cast(list[Any], tbody["tool_calls_detail"])) >= 1
    assert len(cast(list[Any], tbody["steps_detail"])) >= 1


def test_unknown_run_404(api_env: tuple[TestClient, Path]) -> None:
    client, _ = api_env
    assert client.get("/runs/does-not-exist").status_code == 404


def test_health(api_env: tuple[TestClient, Path]) -> None:
    client, _ = api_env
    assert client.get("/health").json() == {"status": "ok"}
