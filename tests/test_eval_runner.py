"""Offline eval runner: predictions, harness labels, resume, metrics reports."""

from __future__ import annotations

import json
from pathlib import Path

from sweagent_lab.config.loader import load_experiment
from sweagent_lab.config.models import RuntimeConfig
from sweagent_lab.db.session import create_engine_from_url, create_session_factory, init_db
from sweagent_lab.eval.harness import FakeHarness, UnlabeledHarness
from sweagent_lab.eval.predictions import read_predictions_jsonl
from sweagent_lab.eval.runner import run_evaluation
from sweagent_lab.eval.types import Prediction
from sweagent_lab.tracing.jsonl import JsonlTraceRecorder
from sweagent_lab.tracing.postgres import PostgresTraceRecorder


def test_offline_eval_writes_metrics_and_predictions(tmp_path: Path) -> None:
    experiment = load_experiment(Path("configs/experiments/baseline_v1.yaml"))
    runtime = RuntimeConfig(
        database_url=f"sqlite:///{tmp_path / 'eval.db'}",
        cache_dir=tmp_path / "cache",
        output_dir=tmp_path / "outputs",
        parallelism=1,
    )
    engine = create_engine_from_url(runtime.database_url)
    init_db(engine)
    recorder = PostgresTraceRecorder(create_session_factory(engine))

    result = run_evaluation(
        experiment,
        runtime,
        recorder=recorder,
        mode="offline",
        instances_json=Path("tests/fixtures/pilot_5.json"),
        max_workers=1,
    )

    assert result.metrics.n_instances == 5
    assert result.metrics_json.is_file()
    assert result.metrics_md.is_file()
    assert result.predictions_path.is_file()
    payload = json.loads(result.metrics_json.read_text(encoding="utf-8"))
    assert payload["n_instances"] == 5
    assert "resolve_rate" in payload
    assert "resolve_rate_ci" in payload
    md = result.metrics_md.read_text(encoding="utf-8")
    assert "resolve_rate" in md
    assert "bootstrap" in md

    preds = read_predictions_jsonl(result.predictions_path)
    assert len(preds) == 5
    assert {p.instance_id for p in preds} == set(experiment.dataset.instance_ids)
    for pred in preds:
        assert pred.model_name_or_path == experiment.model.model_id
        assert "instance_id" in pred.to_dict()
        assert "model_patch" in pred.to_dict()

    # UnlabeledHarness: no research resolve labels from offline smoke.
    assert result.metrics.n_resolved == 0
    assert abs(result.metrics.resolve_rate - 0.0) < 1e-9

    rebuilt = recorder.reconstruct(result.run_id)
    assert rebuilt.status == "completed"
    for inst in rebuilt.instances:
        assert inst.get("resolved") is None
        assert inst.get("harness_log")


def test_fake_harness_does_not_set_resolved(tmp_path: Path) -> None:
    results = FakeHarness().evaluate(
        [
            Prediction(
                instance_id="x",
                model_name_or_path="m",
                model_patch="diff --git a/f b/f\n",
            )
        ],
        run_id="r",
        dataset_name="swebench_lite",
        output_dir=tmp_path / "harness",
    )
    assert len(results) == 1
    assert results[0].resolved is None
    assert results[0].meta.get("smoke_nonempty_patch") is True


def test_unlabeled_harness_leaves_resolved_none(tmp_path: Path) -> None:
    results = UnlabeledHarness().evaluate(
        [
            Prediction(
                instance_id="x",
                model_name_or_path="m",
                model_patch="patch",
            )
        ],
        run_id="r",
        dataset_name="swebench_lite",
        output_dir=tmp_path / "harness",
    )
    assert results[0].resolved is None
    assert results[0].meta.get("backend") == "unlabeled"


def test_eval_resume_skips_completed(tmp_path: Path) -> None:
    experiment = load_experiment(Path("configs/experiments/baseline_v1.yaml"))
    runtime = RuntimeConfig(
        database_url="sqlite://",
        cache_dir=tmp_path / "cache",
        output_dir=tmp_path / "outputs",
        parallelism=1,
    )
    recorder = JsonlTraceRecorder(tmp_path / "traces")
    first = run_evaluation(
        experiment,
        runtime,
        recorder=recorder,
        mode="offline",
        instances_json=Path("tests/fixtures/pilot_5.json"),
        max_workers=1,
    )
    # Second call should resume same run_id and skip all instances.
    second = run_evaluation(
        experiment,
        runtime,
        recorder=recorder,
        mode="offline",
        instances_json=Path("tests/fixtures/pilot_5.json"),
        max_workers=1,
    )
    assert second.run_id == first.run_id
    assert second.metrics.n_instances == 5
