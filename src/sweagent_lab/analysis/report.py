"""Render baseline report markdown from regenerated metrics (never hand-edited)."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from sweagent_lab.analysis.aggregate import PooledSummary
from sweagent_lab.analysis.published import render_published_section
from sweagent_lab.eval.types import MetricsReport


def render_baseline_report(
    *,
    experiment_name: str,
    config_path: str,
    pooled: PooledSummary,
    reports: list[MetricsReport],
    failures_csv: str | None,
    regenerated_from: str,
) -> str:
    """Build ``docs/baseline_report.md`` body from pooled + per-seed metrics."""
    lines: list[str] = [
        f"# Baseline report: {experiment_name}",
        "",
        "All numeric results in this file are **regenerated from stored traces**",
        f"via `make report` (`{regenerated_from}`). Do not hand-edit numbers.",
        "",
        f"- config: `{config_path}`",
        f"- seeds: {pooled.n_seeds}",
        f"- instance-trials (pooled): {pooled.n_instance_trials}",
        f"- resolved (pooled): {pooled.n_resolved}",
        (
            f"- resolve_rate (pooled): {pooled.resolve_rate:.4f} "
            f"(95% CI [{pooled.resolve_rate_ci.low:.4f}, "
            f"{pooled.resolve_rate_ci.high:.4f}]; "
            f"bootstrap n={pooled.resolve_rate_ci.n_resamples}, "
            f"seed={pooled.resolve_rate_ci.seed})"
        ),
        f"- mean cost/instance USD: {pooled.mean_cost_per_instance:.6f}",
        (
            f"- mean cost/resolved USD: {pooled.mean_cost_per_resolved:.6f}"
            if pooled.mean_cost_per_resolved is not None
            else "- mean cost/resolved USD: n/a"
        ),
        f"- mean LLM calls: {pooled.mean_llm_calls:.2f}",
        f"- mean wall seconds: {pooled.mean_wall_seconds:.2f}",
        "",
        "## Per-seed results",
        "",
        "| seed | run_id | n | resolved | resolve_rate | cost/inst | mean calls | mean wall_s |",
        "| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for s in pooled.per_seed:
        lines.append(
            f"| {s.seed} | `{s.run_id}` | {s.n_instances} | {s.n_resolved} | "
            f"{s.resolve_rate:.4f} | {s.cost_per_instance:.6f} | "
            f"{s.mean_llm_calls:.2f} | {s.mean_wall_seconds:.2f} |"
        )
    lines.extend(["", "## Cost breakdown (pooled)", ""])
    lines.append(f"- total instance-trials: {pooled.n_instance_trials}")
    lines.append(f"- mean cost per instance: ${pooled.mean_cost_per_instance:.6f}")
    if pooled.mean_cost_per_resolved is not None:
        lines.append(f"- mean cost per resolved: ${pooled.mean_cost_per_resolved:.6f}")
    else:
        lines.append("- mean cost per resolved: n/a (zero resolves)")
    lines.extend(["", "## Termination reasons (pooled)", ""])
    for reason, count in pooled.termination_reasons.items():
        lines.append(f"- {reason}: {count}")
    lines.append("")
    lines.append(render_published_section())
    if failures_csv:
        lines.extend(
            [
                "## Failure export",
                "",
                f"Unresolved / unlabeled instances: `{failures_csv}`",
                "(columns `category`, `root_cause`, `notes` left blank for manual taxonomy).",
                "",
            ]
        )
    else:
        lines.extend(
            [
                "## Failure export",
                "",
                "No unresolved instances in the regenerated runs.",
                "",
            ]
        )
    lines.extend(
        [
            "## Regenerated run ids",
            "",
        ]
    )
    for report in sorted(reports, key=lambda r: r.seed):
        lines.append(
            f"- seed={report.seed} run_id=`{report.run_id}` config_hash=`{report.config_hash}`"
        )
    lines.append("")
    return "\n".join(lines)


def write_report_bundle(
    *,
    report_md: Path,
    report_json: Path,
    failures_csv: Path,
    experiment_name: str,
    config_path: str,
    pooled: PooledSummary,
    reports: list[MetricsReport],
    failure_rows: list[dict[str, object]],
    regenerated_from: str,
) -> None:
    """Write markdown report, JSON sidecar, and failures CSV."""
    from sweagent_lab.analysis.failures import write_failures_csv

    write_failures_csv(failures_csv, failure_rows)
    md = render_baseline_report(
        experiment_name=experiment_name,
        config_path=config_path,
        pooled=pooled,
        reports=reports,
        failures_csv=str(failures_csv) if failure_rows else None,
        regenerated_from=regenerated_from,
    )
    report_md.parent.mkdir(parents=True, exist_ok=True)
    report_md.write_text(md, encoding="utf-8")
    payload = {
        "experiment_name": experiment_name,
        "config_path": config_path,
        "regenerated_from": regenerated_from,
        "pooled": asdict(pooled),
        "per_seed_reports": [asdict(r) for r in reports],
    }
    report_json.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
