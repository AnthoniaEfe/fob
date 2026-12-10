"""Load experiment YAML and runtime settings."""

import sys
from pathlib import Path

import yaml
from pydantic import ValidationError

from sweagent_lab.config.hashing import config_hash
from sweagent_lab.config.models import ExperimentConfig, RuntimeConfig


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
    """Validate ``path``, print its hash, and state that no run was started.

    Returns 0 when the file validates and 1 when it does not.
    """
    try:
        cfg = load_experiment(path)
    except (OSError, ValueError, ValidationError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(config_hash(cfg))
    print(pending_message)
    return 0
