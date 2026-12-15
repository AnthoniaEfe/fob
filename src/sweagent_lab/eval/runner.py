"""Evaluation runner: agent loop → predictions → harness → metrics."""

from __future__ import annotations

import json
import traceback
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sweagent_lab.config.hashing import config_hash
from sweagent_lab.config.models import ExperimentConfig, RuntimeConfig
from sweagent_lab.data.loader import resolve_instances
from sweagent_lab.data.models import Instance, to_agent_task
from sweagent_lab.eval.gitinfo import current_git_sha
from sweagent_lab.eval.harness import Harness, OfficialHarness, UnlabeledHarness
from sweagent_lab.eval.metrics import compute_metrics
from sweagent_lab.eval.predictions import write_predictions_jsonl
from sweagent_lab.eval.report import write_metrics_reports
from sweagent_lab.eval.types import (
    EvalMode,
    InstanceRunRecord,
    MetricsReport,
    Prediction,
)
from sweagent_lab.experiments.variant import single_variant
from sweagent_lab.llm.factory import build_llm_client
from sweagent_lab.llm.fake import FakeLLMClient
from sweagent_lab.llm.protocol import LLMClient
from sweagent_lab.llm.types import ChatMessage, LLMResponse, TokenUsage, ToolCallRequest
from sweagent_lab.orchestration.budget import SharedBudget
from sweagent_lab.orchestration.single import SingleAgentOrchestrator
from sweagent_lab.sandbox.docker import DockerSandbox
from sweagent_lab.sandbox.protocol import Sandbox
from sweagent_lab.tracing.protocol import RunStart, TraceRecorder
from sweagent_lab.tracing.record import finish_from_agent_result

SandboxFactory = Callable[[str], Sandbox]
LLMFactory = Callable[[], LLMClient]


@dataclass(frozen=True)
class EvalRunResult:
    """Paths and identifiers produced by one eval invocation."""

    run_id: str
    output_dir: Path
    metrics: MetricsReport
    metrics_json: Path
    metrics_md: Path
    predictions_path: Path


def run_dir_for(
    runtime: RuntimeConfig,
    experiment: ExperimentConfig,
    cfg_hash: str,
) -> Path:
    """Stable output directory for a config hash + seed."""
    short = cfg_hash.removeprefix("sha256:")[:12]
    return runtime.output_dir / experiment.name / short / f"seed_{experiment.seed}"


def _tool_response(*calls: ToolCallRequest) -> LLMResponse:
    return LLMResponse(
        message=ChatMessage(role="assistant", content=None, tool_calls=list(calls)),
        tool_calls=list(calls),
        usage=TokenUsage(input_tokens=8, output_tokens=4),
        cost_usd=0.0001,
        latency_ms=1.0,
    )


def default_offline_llm() -> LLMClient:
    """Deterministic LLM: append a marker line then submit (non-empty patch)."""
    state = {"edited": False}

    def scripted(messages: Any) -> LLMResponse:
        del messages
        if not state["edited"]:
            state["edited"] = True
            return _tool_response(
                ToolCallRequest(
                    id="edit-1",
                    name="edit_file",
                    arguments=(
                        '{"path":"README.md","old_str":"repo\\n","new_str":"repo\\npilot\\n"}'
                    ),
                )
            )
        return _tool_response(ToolCallRequest(id="submit-1", name="submit", arguments="{}"))

    return FakeLLMClient([scripted for _ in range(10_000)])


def _completed_instance_ids(recorder: TraceRecorder, run_id: str) -> set[str]:
    try:
        rebuilt = recorder.reconstruct(run_id)
    except KeyError:
        return set()
    done: set[str] = set()
    for inst in rebuilt.instances:
        if inst.get("status") in {"completed", "error"}:
            done.add(str(inst["instance_id"]))
    return done


def _load_run_meta(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    loaded: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        return None
    return dict(loaded)


def _write_run_meta(path: Path, meta: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _run_one_instance(
    *,
    instance: Instance,
    experiment: ExperimentConfig,
    recorder: TraceRecorder,
    run_id: str,
    llm_factory: LLMFactory,
    sandbox_factory: SandboxFactory,
) -> None:
    """Execute one instance with isolation; failures are recorded, not raised."""
    ri_id = recorder.start_instance(run_id, instance.instance_id)
    sandbox = sandbox_factory(instance.instance_id)
    try:
        sandbox.start(instance)
        llm = llm_factory()
        orch = SingleAgentOrchestrator(
            llm=llm,
            prompt_version=experiment.prompt_version,
            recorder=recorder,
            run_instance_id=ri_id,
        )
        budget = SharedBudget.from_budget_config(experiment.budget)
        run_result = orch.run(
            to_agent_task(instance),
            sandbox,
            budget,
            single_variant(),
        )
        finish_from_agent_result(recorder, ri_id, run_result.to_agent_result())
    except Exception as exc:
        finish_from_agent_result(
            recorder,
            ri_id,
            # Minimal AgentResult-shaped finish via InstanceSummary path:
            # reuse finish_from_agent_result only with AgentResult.
            _error_agent_result(instance.instance_id, exc, sandbox),
        )
    finally:
        try:
            sandbox.stop()
        except Exception:
            pass


def _error_agent_result(instance_id: str, exc: BaseException, sandbox: Sandbox) -> Any:
    from sweagent_lab.agent.types import AgentResult

    patch = ""
    try:
        patch = sandbox.get_diff()
    except Exception:
        patch = ""
    return AgentResult(
        instance_id=instance_id,
        termination_reason="error",
        patch=patch,
        steps=0,
        llm_calls=0,
        total_cost_usd=0.0,
        wall_seconds=0.0,
        error=f"{exc}\n{traceback.format_exc()}",
    )


def _records_from_reconstruct(
    rebuilt_instances: list[dict[str, Any]],
) -> list[InstanceRunRecord]:
    records: list[InstanceRunRecord] = []
    for inst in rebuilt_instances:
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


def run_evaluation(
    experiment: ExperimentConfig,
    runtime: RuntimeConfig,
    *,
    recorder: TraceRecorder,
    mode: EvalMode = "offline",
    instances_json: Path | None = None,
    harness: Harness | None = None,
    llm_factory: LLMFactory | None = None,
    sandbox_factory: SandboxFactory | None = None,
    max_workers: int | None = None,
    run_id: str | None = None,
) -> EvalRunResult:
    """Run the full eval pipeline and write metrics JSON + markdown.

    If ``run_id`` is provided (API pre-registration), that id is reused and
    ``run_meta.json`` is written/updated without calling ``start_run`` again.
    """
    cfg_hash = config_hash(experiment)
    out = run_dir_for(runtime, experiment, cfg_hash)
    out.mkdir(parents=True, exist_ok=True)
    meta_path = out / "run_meta.json"
    meta = _load_run_meta(meta_path)
    if run_id is not None:
        _write_run_meta(
            meta_path,
            {
                "run_id": run_id,
                "config_hash": cfg_hash,
                "experiment_name": experiment.name,
                "seed": experiment.seed,
                "mode": mode,
            },
        )
    elif meta and meta.get("config_hash") == cfg_hash and meta.get("run_id"):
        run_id = str(meta["run_id"])
    else:
        run_id = recorder.start_run(
            RunStart(
                config_hash=cfg_hash,
                experiment_name=experiment.name,
                prompt_version=experiment.prompt_version,
                model_id=experiment.model.model_id,
                seed=experiment.seed,
                git_sha=current_git_sha(),
                meta={"mode": mode},
            )
        )
        _write_run_meta(
            meta_path,
            {
                "run_id": run_id,
                "config_hash": cfg_hash,
                "experiment_name": experiment.name,
                "seed": experiment.seed,
                "mode": mode,
            },
        )

    rows = None
    if instances_json is not None:
        from sweagent_lab.data.loader import load_rows_from_json

        rows = load_rows_from_json(instances_json)
    instances = resolve_instances(experiment, cache_dir=runtime.cache_dir, rows=rows)
    completed = _completed_instance_ids(recorder, run_id)
    pending = [i for i in instances if i.instance_id not in completed]

    if llm_factory is None:
        if mode == "offline":
            llm_factory = default_offline_llm
        else:
            client = build_llm_client(experiment, runtime)

            def _live() -> LLMClient:
                return client

            llm_factory = _live

    if sandbox_factory is None:
        if mode == "offline":
            sandbox_factory = _offline_sandbox_factory(out / "workspaces")
        else:

            def _docker(_instance_id: str) -> Sandbox:
                return DockerSandbox()

            sandbox_factory = _docker

    workers = max_workers if max_workers is not None else max(1, runtime.parallelism)
    if pending:
        if workers == 1:
            for inst in pending:
                _run_one_instance(
                    instance=inst,
                    experiment=experiment,
                    recorder=recorder,
                    run_id=run_id,
                    llm_factory=llm_factory,
                    sandbox_factory=sandbox_factory,
                )
        else:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = [
                    pool.submit(
                        _run_one_instance,
                        instance=inst,
                        experiment=experiment,
                        recorder=recorder,
                        run_id=run_id,
                        llm_factory=llm_factory,
                        sandbox_factory=sandbox_factory,
                    )
                    for inst in pending
                ]
                for fut in as_completed(futures):
                    fut.result()

    rebuilt = recorder.reconstruct(run_id)
    model_name = experiment.model.model_id
    predictions = [
        Prediction(
            instance_id=str(row["instance_id"]),
            model_name_or_path=model_name,
            model_patch=str(row.get("patch") or ""),
        )
        for row in rebuilt.instances
    ]
    preds_path = out / "predictions.jsonl"
    write_predictions_jsonl(preds_path, predictions)

    if harness is None:
        harness = UnlabeledHarness() if mode == "offline" else OfficialHarness(max_workers=workers)
    harness_dir = out / "harness"
    harness_results = harness.evaluate(
        predictions,
        run_id=run_id,
        dataset_name=experiment.dataset.name,
        output_dir=harness_dir,
    )
    by_id = {h.instance_id: h for h in harness_results}
    for row in rebuilt.instances:
        hid = str(row["instance_id"])
        hres = by_id.get(hid)
        if hres is None:
            continue
        recorder.record_eval_result(
            str(row["run_instance_id"]),
            resolved=hres.resolved,
            harness_log=hres.harness_log,
            meta=hres.meta,
        )

    recorder.finish_run(run_id, status="completed")
    final = recorder.reconstruct(run_id)
    records = _records_from_reconstruct(final.instances)
    metrics = compute_metrics(
        run_id=run_id,
        config_hash=cfg_hash,
        experiment_name=experiment.name,
        seed=experiment.seed,
        instances=records,
    )
    json_path, md_path = write_metrics_reports(out, metrics)
    return EvalRunResult(
        run_id=run_id,
        output_dir=out,
        metrics=metrics,
        metrics_json=json_path,
        metrics_md=md_path,
        predictions_path=preds_path,
    )


def _offline_sandbox_factory(root: Path) -> SandboxFactory:
    """Build per-instance OfflineSandbox under ``root``."""
    from sweagent_lab.sandbox.offline import OfflineSandbox

    root.mkdir(parents=True, exist_ok=True)

    def factory(instance_id: str) -> Sandbox:
        path = root / instance_id.replace("/", "__")
        path.mkdir(parents=True, exist_ok=True)
        return OfflineSandbox(path)

    return factory
