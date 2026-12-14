"""Export unresolved instances for manual failure taxonomy."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

FAILURE_CSV_FIELDS = [
    "run_id",
    "seed",
    "instance_id",
    "termination_reason",
    "resolved",
    "cost_usd",
    "llm_calls",
    "wall_seconds",
    "error",
    "category",
    "root_cause",
    "notes",
]


def write_failures_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    """Write failure-export CSV with empty taxonomy columns for manual fill."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FAILURE_CSV_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in FAILURE_CSV_FIELDS})
