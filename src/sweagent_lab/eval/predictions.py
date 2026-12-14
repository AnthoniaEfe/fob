"""Export predictions in official SWE-bench JSONL format."""

from __future__ import annotations

import json
from pathlib import Path

from sweagent_lab.eval.types import Prediction


def write_predictions_jsonl(path: Path, predictions: list[Prediction]) -> None:
    """Write one JSON object per line with required SWE-bench fields."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for pred in predictions:
            fh.write(json.dumps(pred.to_dict(), ensure_ascii=True) + "\n")


def read_predictions_jsonl(path: Path) -> list[Prediction]:
    """Load predictions from a JSONL file."""
    rows: list[Prediction] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        obj: dict[str, object] = json.loads(line)
        rows.append(
            Prediction(
                instance_id=str(obj["instance_id"]),
                model_name_or_path=str(obj["model_name_or_path"]),
                model_patch=str(obj.get("model_patch") or ""),
            )
        )
    return rows
