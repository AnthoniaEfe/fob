"""Validate an experiment config. Report generation arrives in M9."""

import argparse
from pathlib import Path

from sweagent_lab.config.loader import run_config_check

_PENDING = "Report generation starts in M9. No report was written."


def main(argv: list[str] | None = None) -> int:
    """Print the config hash for ``--config`` without writing a report."""
    parser = argparse.ArgumentParser(
        description="Validate an experiment config and print its hash."
    )
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args(argv)
    return run_config_check(args.config, pending_message=_PENDING)


if __name__ == "__main__":
    raise SystemExit(main())
