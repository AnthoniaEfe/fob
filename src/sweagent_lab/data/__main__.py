"""Freeze a deterministic SWE-bench instance-ID subset into YAML."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

from sweagent_lab.config.models import DatasetName
from sweagent_lab.data.loader import DATASET_REPOS, load_dataset_rows
from sweagent_lab.data.subset import select_instance_ids


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Freeze a deterministic SWE-bench instance-ID subset into YAML."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    freeze = sub.add_parser("freeze", help="Select instance IDs and write a YAML file.")
    freeze.add_argument(
        "--dataset",
        choices=sorted(DATASET_REPOS),
        required=True,
        help="Logical dataset name (maps to a Hugging Face repo).",
    )
    freeze.add_argument("--seed", type=int, required=True, help="Subset RNG seed.")
    freeze.add_argument("--size", type=int, required=True, help="Number of instance IDs.")
    freeze.add_argument(
        "--out",
        type=Path,
        required=True,
        help="Output YAML path (dataset fragment or experiment skeleton).",
    )
    freeze.add_argument(
        "--cache-dir",
        type=Path,
        default=None,
        help="Optional Hugging Face datasets cache directory.",
    )
    freeze.add_argument(
        "--skeleton",
        action="store_true",
        help="Write a full ExperimentConfig skeleton with placeholders filled for dataset.",
    )
    return parser


def freeze_subset(
    *,
    dataset: DatasetName,
    seed: int,
    size: int,
    out: Path,
    cache_dir: Path | None,
    skeleton: bool,
) -> list[str]:
    """Load IDs from HF, select a subset, and write YAML. Returns the frozen IDs."""
    rows = load_dataset_rows(dataset, cache_dir=cache_dir)
    all_ids = [str(row["instance_id"]) for row in rows]
    selected = select_instance_ids(all_ids, seed=seed, size=size)
    if skeleton:
        payload: dict[str, object] = {
            "schema_version": 1,
            "name": f"{dataset}_seed{seed}_n{size}",
            "seed": seed,
            "model": {
                "provider": "openai",
                "model_id": "REPLACE_ME",
                "temperature": 0.0,
                "max_output_tokens": 4096,
                "input_usd_per_1m_tokens": 0.0,
                "output_usd_per_1m_tokens": 0.0,
            },
            "prompt_version": "react_v1",
            "dataset": {
                "name": dataset,
                "subset_seed": seed,
                "instance_ids": selected,
            },
            "budget": {
                "max_steps": 50,
                "max_usd": 1.0,
                "max_wall_seconds": 3600,
            },
        }
    else:
        payload = {
            "name": dataset,
            "subset_seed": seed,
            "instance_ids": selected,
        }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        yaml.safe_dump(payload, sort_keys=False, default_flow_style=False),
        encoding="utf-8",
    )
    return selected


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command != "freeze":
        parser.error(f"unknown command: {args.command}")
    try:
        selected = freeze_subset(
            dataset=args.dataset,
            seed=args.seed,
            size=args.size,
            out=args.out,
            cache_dir=args.cache_dir,
            skeleton=args.skeleton,
        )
    except (OSError, ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(f"wrote {len(selected)} instance ids to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
