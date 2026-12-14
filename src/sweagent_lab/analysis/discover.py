"""Discover completed eval runs under the output directory."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DiscoveredRun:
    """One finished (or in-progress) eval directory with run_meta.json."""

    run_id: str
    config_hash: str
    experiment_name: str
    seed: int
    mode: str | None
    run_dir: Path
    meta_path: Path


def discover_runs(
    output_dir: Path,
    *,
    experiment_name: str | None = None,
) -> list[DiscoveredRun]:
    """Scan ``output_dir/**/run_meta.json`` and return matching runs."""
    if not output_dir.is_dir():
        return []
    found: list[DiscoveredRun] = []
    for meta_path in sorted(output_dir.glob("**/run_meta.json")):
        try:
            raw: object = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(raw, dict):
            continue
        name = str(raw.get("experiment_name") or "")
        if experiment_name is not None and name != experiment_name:
            continue
        run_id = raw.get("run_id")
        cfg_hash = raw.get("config_hash")
        seed = raw.get("seed")
        if not isinstance(run_id, str) or not isinstance(cfg_hash, str):
            continue
        if not isinstance(seed, int):
            continue
        mode_val = raw.get("mode")
        mode = str(mode_val) if isinstance(mode_val, str) else None
        found.append(
            DiscoveredRun(
                run_id=run_id,
                config_hash=cfg_hash,
                experiment_name=name,
                seed=seed,
                mode=mode,
                run_dir=meta_path.parent,
                meta_path=meta_path,
            )
        )
    return found
