"""CLI: regenerate baseline report from stored traces."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sweagent_lab.analysis.aggregate import pool_reports
from sweagent_lab.analysis.discover import DiscoverError, discover_runs
from sweagent_lab.analysis.load_metrics import metrics_from_recorder, unresolved_rows
from sweagent_lab.analysis.report import write_report_bundle
from sweagent_lab.config.hashing import config_hash
from sweagent_lab.config.loader import load_experiment, load_runtime
from sweagent_lab.data.subset import require_frozen_subset
from sweagent_lab.db.session import create_engine_from_url, create_session_factory, init_db
from sweagent_lab.eval.types import MetricsReport
from sweagent_lab.tracing.jsonl import JsonlTraceRecorder
from sweagent_lab.tracing.postgres import PostgresTraceRecorder
from sweagent_lab.tracing.protocol import TraceRecorder


def _build_recorder(kind: str, *, runtime_output: Path, database_url: str) -> TraceRecorder:
    if kind == "jsonl":
        return JsonlTraceRecorder(runtime_output / "_traces")
    engine = create_engine_from_url(database_url)
    if database_url.startswith("sqlite"):
        init_db(engine)
    return PostgresTraceRecorder(create_session_factory(engine))


def main(argv: list[str] | None = None) -> int:
    """Regenerate metrics + ``docs/baseline_report.md`` from stored runs."""
    parser = argparse.ArgumentParser(
        description="Regenerate baseline report from TraceRecorder storage."
    )
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument(
        "--report-md",
        type=Path,
        default=Path("docs/baseline_report.md"),
        help="Markdown report output path.",
    )
    parser.add_argument(
        "--report-json",
        type=Path,
        default=None,
        help="JSON sidecar (default: alongside report-md as baseline_report.json).",
    )
    parser.add_argument(
        "--failures-csv",
        type=Path,
        default=None,
        help="Failure export CSV (default: outputs/<name>/failures.csv).",
    )
    parser.add_argument(
        "--recorder",
        choices=("jsonl", "sql"),
        default="sql",
        help="Trace backend used when the runs were recorded (default: sql / DB).",
    )
    parser.add_argument(
        "--run-id",
        action="append",
        default=[],
        help="Explicit run_id(s); if omitted, discover under output_dir/<name>/.",
    )
    args = parser.parse_args(argv)

    experiment = load_experiment(args.config)
    require_frozen_subset(experiment)
    runtime = load_runtime()
    print(config_hash(experiment))

    recorder = _build_recorder(
        args.recorder,
        runtime_output=runtime.output_dir,
        database_url=runtime.database_url,
    )

    reports: list[MetricsReport] = []
    if args.run_id:
        for rid in args.run_id:
            rebuilt = recorder.reconstruct(rid)
            reports.append(
                metrics_from_recorder(
                    recorder,
                    rid,
                    experiment_name=rebuilt.experiment_name,
                    seed=rebuilt.seed,
                    config_hash=rebuilt.config_hash,
                )
            )
    else:
        try:
            discovered = discover_runs(
                runtime.output_dir,
                experiment_name=experiment.name,
            )
        except DiscoverError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        if not discovered:
            print(
                f"no runs found under {runtime.output_dir}/{experiment.name}/; "
                "run `make run-eval` / multi-seed baseline first",
                file=sys.stderr,
            )
            return 2
        for item in discovered:
            try:
                reports.append(
                    metrics_from_recorder(
                        recorder,
                        item.run_id,
                        experiment_name=item.experiment_name,
                        seed=item.seed,
                        config_hash=item.config_hash,
                    )
                )
            except KeyError as exc:
                # Fail closed: never silently drop a discovered run from the report.
                print(
                    f"error: cannot reconstruct run_id={item.run_id} "
                    f"(meta={item.meta_path}): {exc}",
                    file=sys.stderr,
                )
                return 2

    if not reports:
        print("no reconstructable runs", file=sys.stderr)
        return 2

    pooled = pool_reports(reports)
    failure_rows: list[dict[str, object]] = []
    for report in reports:
        failure_rows.extend(unresolved_rows(report))

    report_md = args.report_md
    report_json = args.report_json or report_md.with_suffix(".json")
    failures_csv = args.failures_csv or (runtime.output_dir / experiment.name / "failures.csv")
    write_report_bundle(
        report_md=report_md,
        report_json=report_json,
        failures_csv=failures_csv,
        experiment_name=experiment.name,
        config_path=str(args.config),
        pooled=pooled,
        reports=reports,
        failure_rows=failure_rows,
        regenerated_from=f"recorder={args.recorder}",
    )
    print(f"report_md={report_md}")
    print(f"report_json={report_json}")
    print(f"failures_csv={failures_csv}")
    print(f"n_seeds={pooled.n_seeds}")
    print(f"pooled_resolve_rate={pooled.resolve_rate:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
