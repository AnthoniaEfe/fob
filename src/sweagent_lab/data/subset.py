"""Deterministic subset selection and frozen-ID checks."""

import random

from sweagent_lab.config.models import ExperimentConfig


def select_instance_ids(all_ids: list[str], *, seed: int, size: int) -> list[str]:
    """Return ``size`` instance IDs sampled without replacement.

    The universe is sorted first so selection does not depend on HF row order.
    The returned order is the sample order and is significant for the config hash.
    """
    if size < 0:
        raise ValueError(f"size must be non-negative, got {size}")
    if size > len(all_ids):
        raise ValueError(f"size {size} exceeds available instance count {len(all_ids)}")
    universe = sorted(all_ids)
    if size == 0:
        return []
    return random.Random(seed).sample(universe, size)


def require_frozen_subset(cfg: ExperimentConfig) -> None:
    """Reject configs that are not ready to resolve instances.

    ``ExperimentConfig`` still allows an empty list at the schema level so
    incomplete drafts can be hashed. A real resolve or run-config check must
    call this and fail closed.
    """
    ids = cfg.dataset.instance_ids
    if not ids:
        raise ValueError(
            "dataset.instance_ids is empty; freeze a non-empty instance-ID list before running"
        )
    if len(ids) != len(set(ids)):
        seen: set[str] = set()
        dupes: list[str] = []
        for instance_id in ids:
            if instance_id in seen and instance_id not in dupes:
                dupes.append(instance_id)
            seen.add(instance_id)
        raise ValueError(f"dataset.instance_ids contains duplicates: {dupes}")
