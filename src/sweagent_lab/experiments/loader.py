"""Load variant YAML files."""

from __future__ import annotations

from pathlib import Path

import yaml

from sweagent_lab.experiments.variant import VariantConfig


def load_variant(path: Path) -> VariantConfig:
    """Load and validate a variant YAML file."""
    if not path.is_file():
        raise ValueError(f"variant config not found: {path}")
    loaded: object = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise ValueError(f"variant config must be a mapping: {path}")
    return VariantConfig.model_validate(loaded)
