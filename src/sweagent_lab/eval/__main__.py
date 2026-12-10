"""Validate an experiment config. The evaluator arrives in M7."""

import argparse
from pathlib import Path

from sweagent_lab.config.loader import run_config_check

_PENDING = "Evaluation execution starts in M7. No run was started."


def main(argv: list[str] | None = None) -> int:
    """Print the config hash for ``--config`` without starting a run."""
    parser = argparse.ArgumentParser(
        description="Validate an experiment config and print its hash."
    )
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args(argv)
    return run_config_check(args.config, pending_message=_PENDING)


if __name__ == "__main__":
    raise SystemExit(main())
