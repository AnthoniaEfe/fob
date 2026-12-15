"""CLI: ``python -m sweagent_lab.eval --config …``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sweagent_lab.config.hashing import config_hash
from sweagent_lab.config.loader import load_experiment, load_runtime
from sweagent_lab.data.subset import require_frozen_subset
from sweagent_lab.db.session import create_engine_from_url, create_session_factory, init_db
from sweagent_lab.eval.runner import run_evaluation
from sweagent_lab.eval.types import EvalMode
from sweagent_lab.tracing.jsonl import JsonlTraceRecorder
from sweagent_lab.tracing.postgres import PostgresTraceRecorder
from sweagent_lab.tracing.protocol import TraceRecorder


def main(argv: list[str] | None = None) -> int:
    """Run evaluation for ``--config`` and write metrics.json / metrics.md."""
    parser = argparse.ArgumentParser(description="Run SWE-bench evaluation for a config.")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument(
        "--mode",
        choices=("live", "offline"),
        default=None,
        help=(
            "live=Docker+provider LLM+official harness; "
            "offline=local sandbox+FakeLLM+UnlabeledHarness (no resolve labels). "
            "Default: offline (pilot-safe). Pass --mode live for official harness."
        ),
    )
    parser.add_argument(
        "--instances-json",
        type=Path,
        default=None,
        help="Fixture JSON rows (required for offline unless HF cache is available).",
    )
    parser.add_argument(
        "--recorder",
        choices=("jsonl", "sql"),
        default="sql",
        help="Trace backend (default: sql / Postgres or DATABASE_URL). Use jsonl to opt out.",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=None,
        help="Override RuntimeConfig.parallelism for agent + harness workers.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Override experiment.seed (new config hash; for multi-seed baselines).",
    )
    args = parser.parse_args(argv)

    experiment = load_experiment(args.config)
    if args.seed is not None:
        experiment = experiment.model_copy(update={"seed": args.seed})
    require_frozen_subset(experiment)
    runtime = load_runtime()
    cfg_hash = config_hash(experiment)
    print(f"config_hash={cfg_hash}")
    print(f"seed={experiment.seed}")

    mode: EvalMode = args.mode if args.mode is not None else "offline"

    instances_json = args.instances_json
    if mode == "offline" and instances_json is None:
        default_fixture = Path("tests/fixtures/pilot_5.json")
        if default_fixture.is_file():
            instances_json = default_fixture
        else:
            print(
                "offline mode requires --instances-json or tests/fixtures/pilot_5.json",
                file=sys.stderr,
            )
            return 2

    recorder_kind = args.recorder
    recorder: TraceRecorder
    if recorder_kind == "jsonl":
        trace_dir = runtime.output_dir / "_traces"
        recorder = JsonlTraceRecorder(trace_dir)
    else:
        engine = create_engine_from_url(runtime.database_url)
        # SQLite (tests) needs create_all; Postgres should use alembic migrate.
        if runtime.database_url.startswith("sqlite"):
            init_db(engine)
        recorder = PostgresTraceRecorder(create_session_factory(engine))

    result = run_evaluation(
        experiment,
        runtime,
        recorder=recorder,
        mode=mode,
        instances_json=instances_json,
        max_workers=args.max_workers,
    )
    print(f"run_id={result.run_id}")
    print(f"output_dir={result.output_dir}")
    print(f"metrics_json={result.metrics_json}")
    print(f"metrics_md={result.metrics_md}")
    print(f"resolve_rate={result.metrics.resolve_rate:.4f}")
    print(f"n_resolved={result.metrics.n_resolved}/{result.metrics.n_instances}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
