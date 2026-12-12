"""Load experiment YAML and runtime settings."""

import sys
from pathlib import Path

import yaml
from pydantic import ValidationError

from sweagent_lab.config.hashing import config_hash
from sweagent_lab.config.models import ExperimentConfig, RuntimeConfig
from sweagent_lab.data.subset import require_frozen_subset


def load_experiment(path: Path) -> ExperimentConfig:
    """Load and validate an experiment YAML file."""
    if not path.is_file():
        raise ValueError(f"experiment config not found: {path}")
    loaded: object = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise ValueError(f"experiment config must be a mapping: {path}")
    return ExperimentConfig.model_validate(loaded)


def load_runtime() -> RuntimeConfig:
    """Load runtime settings from the environment and an optional ``.env`` file."""
    return RuntimeConfig()


def run_config_check(path: Path, *, pending_message: str) -> int:
    """Validate ``path``, require frozen instance IDs, print hash, and stop.

    Returns 0 when the file validates and has a non-empty frozen subset.
    Returns 1 on schema or frozen-subset errors. Does not start a run.
    """
    try:
        cfg = load_experiment(path)
        require_frozen_subset(cfg)
    except (OSError, ValueError, ValidationError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(config_hash(cfg))
    print(pending_message)
    return 0
