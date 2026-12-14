"""Rebuild MetricsReport from a TraceRecorder (source of truth)."""

from __future__ import annotations

from typing import Any

from sweagent_lab.eval.metrics import compute_metrics
from sweagent_lab.eval.types import InstanceRunRecord, MetricsReport
from sweagent_lab.tracing.protocol import ReconstructedRun, TraceRecorder


def _records_from_reconstruct(rebuilt: ReconstructedRun) -> list[InstanceRunRecord]:
    records: list[InstanceRunRecord] = []
    for inst in rebuilt.instances:
        llm_details = list(inst.get("llm_calls_detail") or [])
        in_tok = sum(int(c.get("input_tokens") or 0) for c in llm_details)
        out_tok = sum(int(c.get("output_tokens") or 0) for c in llm_details)
        resolved = inst.get("resolved")
        resolved_bool: bool | None
        if resolved is None:
            resolved_bool = None
        else:
            resolved_bool = bool(resolved)
        records.append(
            InstanceRunRecord(
                instance_id=str(inst["instance_id"]),
                run_instance_id=str(inst["run_instance_id"]),
                status=str(inst.get("status") or ""),
                termination_reason=(
                    None
                    if inst.get("termination_reason") is None
                    else str(inst["termination_reason"])
                ),
                patch=str(inst.get("patch") or ""),
                steps=int(inst.get("steps") or 0),
                llm_calls=int(inst.get("llm_calls") or 0),
                total_cost_usd=float(inst.get("total_cost_usd") or 0.0),
                wall_seconds=float(inst.get("wall_seconds") or 0.0),
                input_tokens=in_tok,
                output_tokens=out_tok,
                error=None if inst.get("error") is None else str(inst["error"]),
                resolved=resolved_bool,
                harness_log=(None if inst.get("harness_log") is None else str(inst["harness_log"])),
            )
        )
    return records


def metrics_from_recorder(
    recorder: TraceRecorder,
    run_id: str,
    *,
    experiment_name: str,
    seed: int,
    config_hash: str,
) -> MetricsReport:
    """Compute metrics by reconstructing the run from storage."""
    rebuilt = recorder.reconstruct(run_id)
    records = _records_from_reconstruct(rebuilt)
    return compute_metrics(
        run_id=run_id,
        config_hash=config_hash or rebuilt.config_hash,
        experiment_name=experiment_name or rebuilt.experiment_name,
        seed=seed if seed is not None else rebuilt.seed,
        instances=records,
    )


def unresolved_rows(report: MetricsReport) -> list[dict[str, Any]]:
    """Rows for failure-export CSV (manual categorization columns empty)."""
    rows: list[dict[str, Any]] = []
    for inst in report.instances:
        if inst.resolved is True:
            continue
        rows.append(
            {
                "run_id": report.run_id,
                "seed": report.seed,
                "instance_id": inst.instance_id,
                "termination_reason": inst.termination_reason or "",
                "resolved": "" if inst.resolved is None else str(inst.resolved),
                "cost_usd": f"{inst.total_cost_usd:.6f}",
                "llm_calls": inst.llm_calls,
                "wall_seconds": f"{inst.wall_seconds:.3f}",
                "error": (inst.error or "").replace("\n", " ")[:500],
                "category": "",
                "root_cause": "",
                "notes": "",
            }
        )
    return rows
