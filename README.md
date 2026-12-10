# sweagent-lab

Phase 1 foundation for measuring a single-agent baseline on SWE-bench. This
milestone (M0) is the scaffold: packaging, CI, Postgres compose, and a
deterministic experiment-config hash. It does not run an agent or score patches.

## Prerequisites

- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- CPython 3.11 (`make setup` pins it)
- Docker, only for `make db-up`

Install uv if it is missing:

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
```

## Commands

```sh
make setup
make lint
make typecheck
make test
```

Acceptance on a clean clone is `make setup && make lint && make test`.

`make run-eval CONFIG=path/to/experiment.yaml` validates that file and prints
its config hash. Evaluation itself starts in M7. `make report CONFIG=...`
does the same for the report CLI, which starts in M9. Neither command writes
a run or prints metrics.

`make db-up` starts the local Postgres described in `docker-compose.yml`.
Copy `.env.example` to `.env` when a later milestone needs the database URL
or provider keys. Those values are runtime settings and are not part of the
config hash.
