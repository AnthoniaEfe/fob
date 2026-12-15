"""Discover completed eval runs under the output directory."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


class DiscoverError(ValueError):
    """Raised when a ``run_meta.json`` is corrupt or incomplete (fail-closed)."""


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
    """Scan ``output_dir/**/run_meta.json`` and return matching runs.

    Fail-closed: unreadable or incomplete meta raises :class:`DiscoverError`
    unless the file positively names a different ``experiment_name`` than the
    filter (other-experiment skip is allowed).
    """
    if not output_dir.is_dir():
        return []
    found: list[DiscoveredRun] = []
    for meta_path in sorted(output_dir.glob("**/run_meta.json")):
        try:
            raw: object = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise DiscoverError(f"unreadable run_meta: {meta_path}: {exc}") from exc
        if not isinstance(raw, dict):
            raise DiscoverError(f"run_meta is not a JSON object: {meta_path}")

        name_raw = raw.get("experiment_name")
        name = str(name_raw) if isinstance(name_raw, str) else ""
        if experiment_name is not None and name != experiment_name:
            # Only skip when we can positively identify a different experiment.
            if name:
                continue
            raise DiscoverError(f"incomplete run_meta (missing experiment_name): {meta_path}")

        run_id = raw.get("run_id")
        cfg_hash = raw.get("config_hash")
        seed = raw.get("seed")
        if not isinstance(run_id, str) or not run_id:
            raise DiscoverError(f"incomplete run_meta (bad run_id): {meta_path}")
        if not isinstance(cfg_hash, str) or not cfg_hash:
            raise DiscoverError(f"incomplete run_meta (bad config_hash): {meta_path}")
        if not isinstance(seed, int):
            raise DiscoverError(f"incomplete run_meta (bad seed): {meta_path}")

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
