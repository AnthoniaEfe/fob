"""Write metrics reports as JSON and Markdown (regenerable; no hand edits)."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from sweagent_lab.eval.types import MetricsReport


def write_metrics_json(path: Path, report: MetricsReport) -> None:
    """Serialize the full metrics report to JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(report), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def render_metrics_markdown(report: MetricsReport) -> str:
    """Human-readable metrics summary."""
    ci = report.resolve_rate_ci
    cost_res = f"{report.cost_per_resolved:.6f}" if report.cost_per_resolved is not None else "n/a"
    lines = [
        f"# Eval metrics: {report.experiment_name}",
        "",
        f"- run_id: `{report.run_id}`",
        f"- config_hash: `{report.config_hash}`",
        f"- seed: {report.seed}",
        f"- instances: {report.n_instances}",
        f"- resolved: {report.n_resolved}",
        (
            f"- resolve_rate: {report.resolve_rate:.4f} "
            f"(95% CI [{ci.low:.4f}, {ci.high:.4f}]; "
            f"bootstrap n={ci.n_resamples}, seed={ci.seed})"
        ),
        f"- cost_per_instance_usd: {report.cost_per_instance:.6f}",
        f"- cost_per_resolved_usd: {cost_res}",
        f"- mean_llm_calls: {report.mean_llm_calls:.2f}",
        f"- median_llm_calls: {report.median_llm_calls:.2f}",
        f"- mean_input_tokens: {report.mean_input_tokens:.1f}",
        f"- mean_output_tokens: {report.mean_output_tokens:.1f}",
        f"- mean_wall_seconds: {report.mean_wall_seconds:.2f}",
        f"- median_wall_seconds: {report.median_wall_seconds:.2f}",
        "",
        "## Termination reasons",
        "",
    ]
    for reason, count in report.termination_reasons.items():
        lines.append(f"- {reason}: {count}")
    lines.extend(["", "## Instances", ""])
    lines.append("| instance_id | resolved | termination | cost_usd | llm_calls | wall_s |")
    lines.append("| --- | --- | --- | ---: | ---: | ---: |")
    for inst in report.instances:
        resolved = "yes" if inst.resolved is True else "no" if inst.resolved is False else "?"
        lines.append(
            f"| {inst.instance_id} | {resolved} | {inst.termination_reason or ''} | "
            f"{inst.total_cost_usd:.6f} | {inst.llm_calls} | {inst.wall_seconds:.2f} |"
        )
    lines.append("")
    return "\n".join(lines)


def write_metrics_markdown(path: Path, report: MetricsReport) -> None:
    """Write the markdown metrics report."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_metrics_markdown(report), encoding="utf-8")


def write_metrics_reports(output_dir: Path, report: MetricsReport) -> tuple[Path, Path]:
    """Write ``metrics.json`` and ``metrics.md`` under ``output_dir``."""
    json_path = output_dir / "metrics.json"
    md_path = output_dir / "metrics.md"
    write_metrics_json(json_path, report)
    write_metrics_markdown(md_path, report)
    return json_path, md_path
