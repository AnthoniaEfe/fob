"""Official SWE-bench harness adapter + offline unlabeled / smoke helpers."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Protocol, runtime_checkable

from sweagent_lab.eval.types import HarnessInstanceResult, Prediction


@runtime_checkable
class Harness(Protocol):
    """Score predictions; sole source of resolve labels when official."""

    def evaluate(
        self,
        predictions: list[Prediction],
        *,
        run_id: str,
        dataset_name: str,
        output_dir: Path,
    ) -> list[HarnessInstanceResult]:
        """Return per-instance resolved flags and harness logs."""


class UnlabeledHarness:
    """Offline default: record logs only; never set research resolve labels."""

    def evaluate(
        self,
        predictions: list[Prediction],
        *,
        run_id: str,
        dataset_name: str,
        output_dir: Path,
    ) -> list[HarnessInstanceResult]:
        del run_id, dataset_name
        output_dir.mkdir(parents=True, exist_ok=True)
        results: list[HarnessInstanceResult] = []
        for pred in predictions:
            log = (
                "unlabeled_harness: no official SWE-bench resolve label; "
                f"instance_id={pred.instance_id} patch_chars={len(pred.model_patch)}"
            )
            results.append(
                HarnessInstanceResult(
                    instance_id=pred.instance_id,
                    resolved=None,
                    harness_log=log,
                    meta={"backend": "unlabeled"},
                )
            )
        (output_dir / "unlabeled_harness_report.json").write_text(
            json.dumps([r.__dict__ for r in results], indent=2),
            encoding="utf-8",
        )
        return results


class FakeHarness:
    """Test helper: smoke signal in meta only; ``resolved`` stays ``None``.

    Do not use for research resolve rates. Prefer :class:`UnlabeledHarness`
    for offline eval defaults.
    """

    def evaluate(
        self,
        predictions: list[Prediction],
        *,
        run_id: str,
        dataset_name: str,
        output_dir: Path,
    ) -> list[HarnessInstanceResult]:
        del run_id, dataset_name
        output_dir.mkdir(parents=True, exist_ok=True)
        results: list[HarnessInstanceResult] = []
        for pred in predictions:
            nonempty = bool(pred.model_patch.strip())
            log = (
                "fake_harness: smoke only (resolved left unlabeled); "
                f"nonempty_patch={nonempty} "
                f"instance_id={pred.instance_id} patch_chars={len(pred.model_patch)}"
            )
            results.append(
                HarnessInstanceResult(
                    instance_id=pred.instance_id,
                    resolved=None,
                    harness_log=log,
                    meta={
                        "backend": "fake",
                        "smoke_nonempty_patch": nonempty,
                    },
                )
            )
        (output_dir / "fake_harness_report.json").write_text(
            json.dumps([r.__dict__ for r in results], indent=2),
            encoding="utf-8",
        )
        return results


class OfficialHarness:
    """Invoke ``python -m swebench.harness.run_evaluation`` and parse reports."""

    def __init__(
        self,
        *,
        max_workers: int = 1,
        split: str = "test",
        python_executable: str | None = None,
    ) -> None:
        self._max_workers = max_workers
        self._split = split
        self._python = python_executable or sys.executable

    def evaluate(
        self,
        predictions: list[Prediction],
        *,
        run_id: str,
        dataset_name: str,
        output_dir: Path,
    ) -> list[HarnessInstanceResult]:
        from sweagent_lab.eval.predictions import write_predictions_jsonl

        output_dir.mkdir(parents=True, exist_ok=True)
        preds_path = output_dir / "predictions.jsonl"
        write_predictions_jsonl(preds_path, predictions)

        # Map our dataset keys to HF dataset names used by swebench.
        hf_name = {
            "swebench_lite": "SWE-bench/SWE-bench_Lite",
            "swebench_verified": "SWE-bench/SWE-bench_Verified",
        }.get(dataset_name, dataset_name)

        cmd = [
            self._python,
            "-m",
            "swebench.harness.run_evaluation",
            "--dataset_name",
            hf_name,
            "--predictions_path",
            str(preds_path),
            "--run_id",
            run_id,
            "--max_workers",
            str(self._max_workers),
            "--split",
            self._split,
        ]
        completed = subprocess.run(
            cmd,
            cwd=output_dir,
            capture_output=True,
            text=True,
            check=False,
        )
        combined_log = (
            f"$ {' '.join(cmd)}\n"
            f"exit={completed.returncode}\n"
            f"--- stdout ---\n{completed.stdout}\n"
            f"--- stderr ---\n{completed.stderr}\n"
        )
        (output_dir / "harness_invoke.log").write_text(combined_log, encoding="utf-8")
        if completed.returncode != 0:
            raise RuntimeError(
                f"official swebench harness failed (exit {completed.returncode}); "
                f"see {output_dir / 'harness_invoke.log'}"
            )
        return _parse_official_reports(output_dir, predictions, fallback_log=combined_log)


def _parse_official_reports(
    output_dir: Path,
    predictions: list[Prediction],
    *,
    fallback_log: str,
) -> list[HarnessInstanceResult]:
    """Best-effort parse of harness report.json files under the cwd tree."""
    by_id: dict[str, HarnessInstanceResult] = {}
    for report_path in output_dir.rglob("report.json"):
        try:
            payload: object = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict):
            continue
        # Common shapes: {instance_id: {resolved: bool, ...}} or flat.
        for key, value in payload.items():
            if isinstance(value, dict) and "resolved" in value:
                resolved = bool(value["resolved"])
                by_id[str(key)] = HarnessInstanceResult(
                    instance_id=str(key),
                    resolved=resolved,
                    harness_log=report_path.read_text(encoding="utf-8"),
                    meta={"report_path": str(report_path)},
                )
            elif key == "resolved" and "instance_id" in payload:
                iid = str(payload["instance_id"])
                by_id[iid] = HarnessInstanceResult(
                    instance_id=iid,
                    resolved=bool(payload["resolved"]),
                    harness_log=report_path.read_text(encoding="utf-8"),
                    meta={"report_path": str(report_path)},
                )
    results: list[HarnessInstanceResult] = []
    for pred in predictions:
        if pred.instance_id in by_id:
            results.append(by_id[pred.instance_id])
        else:
            results.append(
                HarnessInstanceResult(
                    instance_id=pred.instance_id,
                    resolved=False,
                    harness_log=fallback_log,
                    meta={"parse": "missing_report"},
                )
            )
    return results
