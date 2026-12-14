"""Cost / call total queries over reconstructed runs."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from typing import Any

from sweagent_lab.tracing.protocol import ReconstructedRun, TraceRecorder


@dataclass(frozen=True)
class InstanceCostTotals:
    """Per-instance logged vs summed LLM-call totals."""

    instance_id: str
    run_instance_id: str
    logged_llm_calls: int
    logged_cost_usd: float
    summed_llm_calls: int
    summed_cost_usd: float
    match: bool


@dataclass(frozen=True)
class RunCostTotals:
    """Per-run aggregates with instance-level detail."""

    run_id: str
    logged_llm_calls: int
    logged_cost_usd: float
    summed_llm_calls: int
    summed_cost_usd: float
    match: bool
    instances: list[InstanceCostTotals]


def instance_cost_totals(inst: dict[str, Any]) -> InstanceCostTotals:
    """Compare finish_instance aggregates to summed llm_calls_detail rows."""
    details = list(inst.get("llm_calls_detail") or [])
    summed_calls = len(details)
    summed_cost = float(sum(float(c["cost_usd"]) for c in details))
    logged_calls = int(inst.get("llm_calls") or 0)
    logged_cost = float(inst.get("total_cost_usd") or 0.0)
    return InstanceCostTotals(
        instance_id=str(inst["instance_id"]),
        run_instance_id=str(inst["run_instance_id"]),
        logged_llm_calls=logged_calls,
        logged_cost_usd=logged_cost,
        summed_llm_calls=summed_calls,
        summed_cost_usd=summed_cost,
        match=logged_calls == summed_calls and abs(logged_cost - summed_cost) < 1e-9,
    )


def query_run_cost_totals(run: ReconstructedRun) -> RunCostTotals:
    """Sum logged instance totals and verify against llm_call rows."""
    per_inst = [instance_cost_totals(i) for i in run.instances]
    logged_calls = sum(i.logged_llm_calls for i in per_inst)
    logged_cost = sum(i.logged_cost_usd for i in per_inst)
    summed_calls = sum(i.summed_llm_calls for i in per_inst)
    summed_cost = sum(i.summed_cost_usd for i in per_inst)
    return RunCostTotals(
        run_id=run.run_id,
        logged_llm_calls=logged_calls,
        logged_cost_usd=logged_cost,
        summed_llm_calls=summed_calls,
        summed_cost_usd=summed_cost,
        match=all(i.match for i in per_inst)
        and logged_calls == summed_calls
        and abs(logged_cost - summed_cost) < 1e-9,
        instances=per_inst,
    )


def query_from_recorder(recorder: TraceRecorder, run_id: str) -> RunCostTotals:
    """Reconstruct then compute cost/call totals."""
    return query_run_cost_totals(recorder.reconstruct(run_id))


def main(argv: list[str] | None = None) -> int:
    """CLI: print per-run cost/call totals for a stored run."""
    parser = argparse.ArgumentParser(description="Query run cost and LLM call totals.")
    parser.add_argument("--run-id", required=True)
    parser.add_argument(
        "--database-url",
        default=None,
        help="SQLAlchemy URL (default: RuntimeConfig.database_url)",
    )
    parser.add_argument(
        "--jsonl-dir",
        default=None,
        help="If set, read from JSONL traces in this directory instead of SQL.",
    )
    args = parser.parse_args(argv)

    if args.jsonl_dir:
        from pathlib import Path

        from sweagent_lab.tracing.jsonl import JsonlTraceRecorder

        recorder: TraceRecorder = JsonlTraceRecorder(Path(args.jsonl_dir))
    else:
        from sweagent_lab.config.models import RuntimeConfig
        from sweagent_lab.db.session import create_engine_from_url, create_session_factory
        from sweagent_lab.tracing.postgres import PostgresTraceRecorder

        url = args.database_url or RuntimeConfig().database_url
        engine = create_engine_from_url(url)
        recorder = PostgresTraceRecorder(create_session_factory(engine))

    totals = query_from_recorder(recorder, args.run_id)
    print(json.dumps(asdict(totals), indent=2, sort_keys=True))
    return 0 if totals.match else 1


if __name__ == "__main__":
    sys.exit(main())
