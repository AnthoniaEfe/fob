"""Load and parse SWE-bench instances from Hugging Face or fixtures."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from sweagent_lab.config.models import DatasetName, ExperimentConfig
from sweagent_lab.data.models import Instance
from sweagent_lab.data.subset import require_frozen_subset

DATASET_REPOS: dict[DatasetName, str] = {
    "swebench_lite": "SWE-bench/SWE-bench_Lite",
    "swebench_verified": "SWE-bench/SWE-bench_Verified",
}


def _require_str(row: Mapping[str, Any], key: str) -> str:
    value = row.get(key)
    if not isinstance(value, str):
        raise ValueError(f"instance field {key!r} must be a string, got {type(value).__name__}")
    return value


def _optional_str(row: Mapping[str, Any], key: str) -> str | None:
    value = row.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"instance field {key!r} must be a string or null")
    return value


def normalize_string_list(value: object, *, field_name: str) -> list[str]:
    """Normalize FAIL_TO_PASS / PASS_TO_PASS from list or JSON string."""
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        try:
            parsed: object = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{field_name} is not valid JSON: {exc}") from exc
        value = parsed
    if not isinstance(value, list):
        raise ValueError(f"{field_name} must be a list or JSON list string")
    result: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise ValueError(f"{field_name} entries must be strings")
        result.append(item)
    return result


def parse_instance(row: Mapping[str, Any]) -> Instance:
    """Parse one raw SWE-bench row into a typed ``Instance``."""
    return Instance(
        instance_id=_require_str(row, "instance_id"),
        repo=_require_str(row, "repo"),
        base_commit=_require_str(row, "base_commit"),
        problem_statement=_require_str(row, "problem_statement"),
        patch=_require_str(row, "patch"),
        test_patch=_require_str(row, "test_patch"),
        hints_text=_require_str(row, "hints_text"),
        FAIL_TO_PASS=normalize_string_list(row.get("FAIL_TO_PASS"), field_name="FAIL_TO_PASS"),
        PASS_TO_PASS=normalize_string_list(row.get("PASS_TO_PASS"), field_name="PASS_TO_PASS"),
        version=_optional_str(row, "version"),
        environment_setup_commit=_optional_str(row, "environment_setup_commit"),
        created_at=_optional_str(row, "created_at"),
    )


def load_rows_from_json(path: Path) -> list[dict[str, Any]]:
    """Load synthetic or cached instance rows from a JSON list file."""
    loaded: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, list):
        raise ValueError(f"instance fixture must be a JSON list: {path}")
    rows: list[dict[str, Any]] = []
    for index, item in enumerate(loaded):
        if not isinstance(item, dict):
            raise ValueError(f"instance fixture item {index} must be an object")
        rows.append(dict(item))
    return rows


def load_dataset_rows(
    name: DatasetName,
    *,
    cache_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Download or read the Hugging Face ``test`` split for ``name``."""
    try:
        from datasets import load_dataset  # type: ignore[import-untyped]
    except ImportError as exc:  # pragma: no cover - dependency is required at runtime
        raise RuntimeError(
            "the datasets package is required to load SWE-bench from Hugging Face"
        ) from exc

    repo = DATASET_REPOS[name]
    kwargs: dict[str, Any] = {"split": "test"}
    if cache_dir is not None:
        kwargs["cache_dir"] = str(cache_dir)
    dataset = load_dataset(repo, **kwargs)
    rows: list[dict[str, Any]] = []
    for row in dataset:
        if not isinstance(row, dict):
            raise ValueError(f"unexpected HF row type: {type(row).__name__}")
        rows.append(dict(row))
    return rows


def load_instances(
    name: DatasetName,
    instance_ids: list[str] | None = None,
    *,
    cache_dir: Path | None = None,
    rows: Sequence[Mapping[str, Any]] | None = None,
) -> list[Instance]:
    """Load instances, optionally filtering to ``instance_ids`` in that order.

    Pass ``rows`` to avoid network I/O (tests and fixtures). Otherwise rows are
    loaded from Hugging Face for ``name``.
    """
    source: Sequence[Mapping[str, Any]]
    if rows is not None:
        source = rows
    else:
        source = load_dataset_rows(name, cache_dir=cache_dir)
    parsed = [parse_instance(row) for row in source]
    by_id = {inst.instance_id: inst for inst in parsed}
    if len(by_id) != len(parsed):
        raise ValueError(f"dataset {name!r} contains duplicate instance_id values")
    if instance_ids is None:
        return parsed
    missing = [instance_id for instance_id in instance_ids if instance_id not in by_id]
    if missing:
        raise ValueError(f"unknown instance_id(s) for {name}: {missing}")
    return [by_id[instance_id] for instance_id in instance_ids]


def resolve_instances(
    cfg: ExperimentConfig,
    *,
    cache_dir: Path | None = None,
    rows: Sequence[Mapping[str, Any]] | None = None,
) -> list[Instance]:
    """Require a frozen ID list, then load those instances in config order."""
    require_frozen_subset(cfg)
    return load_instances(
        cfg.dataset.name,
        list(cfg.dataset.instance_ids),
        cache_dir=cache_dir,
        rows=rows,
    )
