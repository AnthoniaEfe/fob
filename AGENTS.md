# Agent instructions

This repository is a research platform, not a demo. The phase-1 contract is
[docs/phase1_spec.md](docs/phase1_spec.md). Current milestone state is
[docs/PROGRESS.md](docs/PROGRESS.md).

Operational rules live in `.cursor/rules/`:

- `00-core.mdc` — scope, research-validity rules, and the milestone workflow
- `10-python-arch.mdc` — typing, protocols, and sandbox constraints
- `20-testing.mdc` — pytest markers and required coverage
- `30-eval-analysis.mdc` — harness and report rules

Build only the current milestone. Do not start the next one unasked.
