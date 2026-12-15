"""Append-only JSONL TraceRecorder (offline / no-Postgres fallback)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from sweagent_lab.llm.types import ChatMessage, TokenUsage
from sweagent_lab.tracing.protocol import (
    DEFAULT_AGENT_ROLE,
    DEFAULT_GRAPH_NODE,
    InstanceSummary,
    ReconstructedRun,
    RunStart,
)


class JsonlTraceRecorder:
    """Write typed events to ``{root}/{run_id}.jsonl``; reconstruct by replay."""

    def __init__(self, root: Path) -> None:
        self._root = root
        self._root.mkdir(parents=True, exist_ok=True)
        self._run_files: dict[str, Path] = {}
        self._instance_run: dict[str, str] = {}

    def _path_for_run(self, run_id: str) -> Path:
        if run_id not in self._run_files:
            path = self._root / f"{run_id}.jsonl"
            self._run_files[run_id] = path
        return self._run_files[run_id]

    def _append(self, run_id: str, event: dict[str, Any]) -> None:
        path = self._path_for_run(run_id)
        payload = dict(event)
        payload.setdefault("ts", datetime.now(UTC).isoformat())
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, ensure_ascii=True, sort_keys=True) + "\n")

    def _run_id_for_instance(self, run_instance_id: str) -> str:
        if run_instance_id in self._instance_run:
            return self._instance_run[run_instance_id]
        # Recover mapping by scanning files (after process restart).
        for path in self._root.glob("*.jsonl"):
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                obj: dict[str, Any] = json.loads(line)
                if (
                    obj.get("event") == "start_instance"
                    and obj.get("run_instance_id") == run_instance_id
                ):
                    run_id = str(obj["run_id"])
                    self._instance_run[run_instance_id] = run_id
                    return run_id
        raise KeyError(f"unknown run_instance_id: {run_instance_id}")

    def start_run(self, info: RunStart) -> str:
        run_id = str(uuid4())
        self._append(
            run_id,
            {
                "event": "start_run",
                "run_id": run_id,
                "config_hash": info.config_hash,
                "experiment_name": info.experiment_name,
                "prompt_version": info.prompt_version,
                "model_id": info.model_id,
                "seed": info.seed,
                "git_sha": info.git_sha,
                "meta": info.meta,
                "variant_config_hash": info.variant_config_hash,
                "status": "running",
            },
        )
        return run_id

    def start_instance(self, run_id: str, instance_id: str) -> str:
        run_instance_id = str(uuid4())
        self._instance_run[run_instance_id] = run_id
        self._append(
            run_id,
            {
                "event": "start_instance",
                "run_id": run_id,
                "run_instance_id": run_instance_id,
                "instance_id": instance_id,
                "status": "running",
            },
        )
        return run_instance_id

    def record_step(
        self,
        run_instance_id: str,
        step_index: int,
        kind: str,
        detail: dict[str, Any],
        *,
        agent_role: str = DEFAULT_AGENT_ROLE,
        graph_node: str = DEFAULT_GRAPH_NODE,
    ) -> None:
        run_id = self._run_id_for_instance(run_instance_id)
        self._append(
            run_id,
            {
                "event": "step",
                "run_instance_id": run_instance_id,
                "step_index": step_index,
                "kind": kind,
                "detail": detail,
                "agent_role": agent_role,
                "graph_node": graph_node,
            },
        )

    def record_llm_call(
        self,
        run_instance_id: str,
        step_index: int,
        *,
        messages: list[ChatMessage],
        response_content: str | None,
        tool_calls: list[dict[str, Any]] | None,
        usage: TokenUsage,
        cost_usd: float,
        finish_reason: str | None,
        latency_ms: float,
        cached: bool,
        agent_role: str = DEFAULT_AGENT_ROLE,
        graph_node: str = DEFAULT_GRAPH_NODE,
    ) -> None:
        run_id = self._run_id_for_instance(run_instance_id)
        self._append(
            run_id,
            {
                "event": "llm_call",
                "run_instance_id": run_instance_id,
                "step_index": step_index,
                "input_tokens": usage.input_tokens,
                "output_tokens": usage.output_tokens,
                "cost_usd": cost_usd,
                "latency_ms": latency_ms,
                "cached": cached,
                "finish_reason": finish_reason,
                "messages": [m.model_dump(mode="json") for m in messages],
                "response": {"content": response_content, "tool_calls": tool_calls},
                "agent_role": agent_role,
                "graph_node": graph_node,
            },
        )

    def record_tool_call(
        self,
        run_instance_id: str,
        step_index: int,
        *,
        tool_name: str,
        arguments: dict[str, Any],
        ok: bool,
        output: str,
        error: str | None,
        agent_role: str = DEFAULT_AGENT_ROLE,
        graph_node: str = DEFAULT_GRAPH_NODE,
    ) -> None:
        run_id = self._run_id_for_instance(run_instance_id)
        self._append(
            run_id,
            {
                "event": "tool_call",
                "run_instance_id": run_instance_id,
                "step_index": step_index,
                "tool_name": tool_name,
                "arguments": arguments,
                "ok": ok,
                "output": output,
                "error": error,
                "agent_role": agent_role,
                "graph_node": graph_node,
            },
        )

    def finish_instance(self, run_instance_id: str, summary: InstanceSummary) -> None:
        run_id = self._run_id_for_instance(run_instance_id)
        self._append(
            run_id,
            {
                "event": "finish_instance",
                "run_instance_id": run_instance_id,
                "status": summary.status,
                "termination_reason": summary.termination_reason,
                "patch": summary.patch,
                "steps": summary.steps,
                "llm_calls": summary.llm_calls,
                "total_cost_usd": summary.total_cost_usd,
                "wall_seconds": summary.wall_seconds,
                "error": summary.error,
            },
        )

    def finish_run(self, run_id: str, status: str = "completed") -> None:
        self._append(run_id, {"event": "finish_run", "run_id": run_id, "status": status})

    def record_eval_result(
        self,
        run_instance_id: str,
        *,
        resolved: bool | None,
        harness_log: str | None,
        meta: dict[str, Any] | None = None,
    ) -> None:
        run_id = self._run_id_for_instance(run_instance_id)
        self._append(
            run_id,
            {
                "event": "eval_result",
                "run_instance_id": run_instance_id,
                "resolved": resolved,
                "harness_log": harness_log,
                "meta": meta,
            },
        )

    def reconstruct(self, run_id: str) -> ReconstructedRun:
        path = self._path_for_run(run_id)
        if not path.is_file():
            raise KeyError(f"unknown run_id: {run_id}")
        run_meta: dict[str, Any] | None = None
        instances: dict[str, dict[str, Any]] = {}
        order: list[str] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            obj: dict[str, Any] = json.loads(line)
            event = obj.get("event")
            if event == "start_run":
                run_meta = obj
            elif event == "start_instance":
                rid = str(obj["run_instance_id"])
                order.append(rid)
                instances[rid] = {
                    "run_instance_id": rid,
                    "instance_id": obj["instance_id"],
                    "status": "running",
                    "termination_reason": None,
                    "patch": None,
                    "steps": 0,
                    "llm_calls": 0,
                    "total_cost_usd": 0.0,
                    "wall_seconds": 0.0,
                    "error": None,
                    "resolved": None,
                    "harness_log": None,
                    "steps_detail": [],
                    "llm_calls_detail": [],
                    "tool_calls_detail": [],
                }
            elif event == "step":
                inst = instances[str(obj["run_instance_id"])]
                inst["steps_detail"].append(
                    {
                        "step_index": obj["step_index"],
                        "kind": obj["kind"],
                        "detail": obj["detail"],
                        "agent_role": obj.get("agent_role", DEFAULT_AGENT_ROLE),
                        "graph_node": obj.get("graph_node", DEFAULT_GRAPH_NODE),
                    }
                )
            elif event == "llm_call":
                inst = instances[str(obj["run_instance_id"])]
                inst["llm_calls_detail"].append(
                    {
                        "step_index": obj["step_index"],
                        "input_tokens": obj["input_tokens"],
                        "output_tokens": obj["output_tokens"],
                        "cost_usd": obj["cost_usd"],
                        "latency_ms": obj["latency_ms"],
                        "cached": obj["cached"],
                        "finish_reason": obj.get("finish_reason"),
                        "messages": obj.get("messages"),
                        "response": obj.get("response"),
                        "agent_role": obj.get("agent_role", DEFAULT_AGENT_ROLE),
                        "graph_node": obj.get("graph_node", DEFAULT_GRAPH_NODE),
                    }
                )
            elif event == "tool_call":
                inst = instances[str(obj["run_instance_id"])]
                inst["tool_calls_detail"].append(
                    {
                        "step_index": obj["step_index"],
                        "tool_name": obj["tool_name"],
                        "arguments": obj.get("arguments"),
                        "ok": obj["ok"],
                        "output": obj.get("output"),
                        "error": obj.get("error"),
                        "agent_role": obj.get("agent_role", DEFAULT_AGENT_ROLE),
                        "graph_node": obj.get("graph_node", DEFAULT_GRAPH_NODE),
                    }
                )
            elif event == "finish_instance":
                inst = instances[str(obj["run_instance_id"])]
                inst["status"] = obj["status"]
                inst["termination_reason"] = obj.get("termination_reason")
                inst["patch"] = obj.get("patch")
                inst["steps"] = obj["steps"]
                inst["llm_calls"] = obj["llm_calls"]
                inst["total_cost_usd"] = obj["total_cost_usd"]
                inst["wall_seconds"] = obj["wall_seconds"]
                inst["error"] = obj.get("error")
            elif event == "eval_result":
                inst = instances[str(obj["run_instance_id"])]
                inst["resolved"] = obj.get("resolved")
                inst["harness_log"] = obj.get("harness_log")
            elif event == "finish_run" and run_meta is not None:
                run_meta["status"] = obj["status"]
        if run_meta is None:
            raise KeyError(f"incomplete run file for run_id: {run_id}")
        return ReconstructedRun(
            run_id=run_id,
            config_hash=str(run_meta["config_hash"]),
            experiment_name=str(run_meta["experiment_name"]),
            prompt_version=str(run_meta["prompt_version"]),
            model_id=str(run_meta["model_id"]),
            seed=int(run_meta["seed"]),
            status=str(run_meta.get("status", "running")),
            instances=[instances[rid] for rid in order],
        )
