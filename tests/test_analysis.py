"""M9: regenerate report from traces; multi-seed pool; failure CSV."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from sweagent_lab.analysis.__main__ import main as analysis_main
from sweagent_lab.analysis.aggregate import pool_reports
from sweagent_lab.analysis.discover import DiscoverError, discover_runs
from sweagent_lab.analysis.failures import write_failures_csv
from sweagent_lab.analysis.load_metrics import metrics_from_recorder, unresolved_rows
from sweagent_lab.analysis.report import write_report_bundle
from sweagent_lab.config.loader import load_experiment
from sweagent_lab.config.models import RuntimeConfig
from sweagent_lab.eval.runner import run_evaluation
from sweagent_lab.tracing.jsonl import JsonlTraceRecorder


def test_pool_and_report_from_two_seeds(tmp_path: Path) -> None:
    base = load_experiment(Path("configs/experiments/baseline_v1.yaml"))
    runtime = RuntimeConfig(
        openai_api_key=None,
        cache_dir=tmp_path / "cache",
        output_dir=tmp_path / "outputs",
        parallelism=1,
    )
    recorder = JsonlTraceRecorder(tmp_path / "traces")
    reports = []
    for seed in (0, 1):
        experiment = base.model_copy(
            update={
                "seed": seed,
                "name": "m9_pilot",
                "dataset": base.dataset.model_copy(
                    update={"instance_ids": ["pilot__alpha-1", "pilot__beta-2"]}
                ),
            }
        )
        result = run_evaluation(
            experiment,
            runtime,
            recorder=recorder,
            mode="offline",
            instances_json=Path("tests/fixtures/pilot_5.json"),
            max_workers=1,
        )
        reports.append(
            metrics_from_recorder(
                recorder,
                result.run_id,
                experiment_name=experiment.name,
                seed=seed,
                config_hash=result.metrics.config_hash,
            )
        )

    pooled = pool_reports(reports)
    assert pooled.n_seeds == 2
    assert pooled.n_instance_trials == 4
    # Offline UnlabeledHarness leaves resolved=None → zero research resolves.
    assert pooled.n_resolved == 0
    assert abs(pooled.resolve_rate - 0.0) < 1e-9

    discovered = discover_runs(runtime.output_dir, experiment_name="m9_pilot")
    assert len(discovered) == 2

    failure_rows: list[dict[str, object]] = []
    for report in reports:
        failure_rows.extend(unresolved_rows(report))
    report_md = tmp_path / "baseline_report.md"
    report_json = tmp_path / "baseline_report.json"
    failures_csv = tmp_path / "failures.csv"
    write_report_bundle(
        report_md=report_md,
        report_json=report_json,
        failures_csv=failures_csv,
        experiment_name="m9_pilot",
        config_path="configs/experiments/baseline_v1.yaml",
        pooled=pooled,
        reports=reports,
        failure_rows=failure_rows,
        regenerated_from="recorder=jsonl",
    )
    text = report_md.read_text(encoding="utf-8")
    assert "regenerated from stored traces" in text
    assert "Per-seed results" in text
    assert "Comparison to published numbers" in text
    assert "UnlabeledHarness" in text or "FakeLLM" in text
    payload = json.loads(report_json.read_text(encoding="utf-8"))
    assert payload["pooled"]["n_seeds"] == 2
    assert failures_csv.is_file()
    with failures_csv.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    # Unlabeled instances appear in the failure export for taxonomy.
    assert len(rows) == 4


def test_discover_raises_on_corrupt_meta(tmp_path: Path) -> None:
    meta = tmp_path / "baseline_v1" / "x" / "run_meta.json"
    meta.parent.mkdir(parents=True)
    meta.write_text("{not-json", encoding="utf-8")
    with pytest.raises(DiscoverError, match="unreadable"):
        discover_runs(tmp_path, experiment_name="baseline_v1")


def test_discover_raises_on_incomplete_matching_meta(tmp_path: Path) -> None:
    meta = tmp_path / "baseline_v1" / "x" / "run_meta.json"
    meta.parent.mkdir(parents=True)
    meta.write_text(
        json.dumps({"experiment_name": "baseline_v1", "run_id": "r1"}),
        encoding="utf-8",
    )
    with pytest.raises(DiscoverError, match="incomplete"):
        discover_runs(tmp_path, experiment_name="baseline_v1")


def test_discover_skips_other_experiment_incomplete_meta(tmp_path: Path) -> None:
    meta = tmp_path / "other" / "run_meta.json"
    meta.parent.mkdir(parents=True)
    meta.write_text(
        json.dumps({"experiment_name": "other_exp", "run_id": "r1"}),
        encoding="utf-8",
    )
    assert discover_runs(tmp_path, experiment_name="baseline_v1") == []


def test_analysis_cli_fails_on_corrupt_discovered_meta(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "outputs"
    run_dir = out / "baseline_v1" / "bad" / "seed_0"
    run_dir.mkdir(parents=True)
    (run_dir / "run_meta.json").write_text("not-json", encoding="utf-8")
    monkeypatch.setenv("OUTPUT_DIR", str(out))
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'a.db'}")
    code = analysis_main(
        [
            "--config",
            "configs/experiments/baseline_v1.yaml",
            "--recorder",
            "sql",
            "--report-md",
            str(tmp_path / "report.md"),
        ]
    )
    assert code == 2
    assert not (tmp_path / "report.md").is_file()


def test_analysis_cli_fails_on_unreconstructable_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Discovered run_meta without matching traces must not soft-skip."""
    out = tmp_path / "outputs"
    run_dir = out / "baseline_v1" / "deadbeef" / "seed_0"
    run_dir.mkdir(parents=True)
    (run_dir / "run_meta.json").write_text(
        json.dumps(
            {
                "run_id": "missing-run-id-should-fail",
                "config_hash": "sha256:deadbeef",
                "experiment_name": "baseline_v1",
                "seed": 0,
                "mode": "offline",
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("OUTPUT_DIR", str(out))
    # Empty traces dir so reconstruct raises KeyError.
    (out / "_traces").mkdir(parents=True, exist_ok=True)
    code = analysis_main(
        [
            "--config",
            "configs/experiments/baseline_v1.yaml",
            "--recorder",
            "jsonl",
            "--report-md",
            str(tmp_path / "report.md"),
        ]
    )
    assert code == 2
    assert not (tmp_path / "report.md").is_file()


def test_failure_csv_has_taxonomy_columns(tmp_path: Path) -> None:
    write_failures_csv(
        tmp_path / "f.csv",
        [
            {
                "run_id": "r",
                "seed": 0,
                "instance_id": "x",
                "termination_reason": "max_steps",
                "resolved": "False",
                "cost_usd": "0.1",
                "llm_calls": 3,
                "wall_seconds": "1.0",
                "error": "",
                "category": "",
                "root_cause": "",
                "notes": "",
            }
        ],
    )
    with (tmp_path / "f.csv").open(encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        assert reader.fieldnames is not None
        assert "category" in reader.fieldnames
        assert "root_cause" in reader.fieldnames
        assert "notes" in reader.fieldnames
        row = next(reader)
        assert row["instance_id"] == "x"
        assert row["category"] == ""
