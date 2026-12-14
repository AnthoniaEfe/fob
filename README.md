# sweagent-lab

Phase 1 foundation for measuring a single-agent baseline on SWE-bench.
Milestones through M5: packaging, CI, Postgres compose, config hash, SWE-bench
load/subset APIs, leakage guard, `DockerSandbox`, tools, LLM client, and the
`ReActAgent` baseline. It does not yet persist traces to Postgres or score
patches with the official harness.

## Prerequisites

- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- CPython 3.11 (`make setup` pins it)
- Docker for `make db-up` and `make test-docker` (SWE-bench amd64 images)
- Network for Hugging Face loads (`make freeze-subset` or
  `@pytest.mark.network`) and for pulling sandbox images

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
Default tests skip `network`, `docker`, and `live` markers.

Sandbox integration (needs Docker; pulls large amd64 SWE-bench images):

```sh
make test-docker
```

`make run-eval CONFIG=path/to/experiment.yaml` validates that file, requires a
non-empty frozen `dataset.instance_ids` list, and prints its config hash.
Evaluation itself starts in M7. `make report CONFIG=...` does the same for the
report CLI, which starts in M9. Neither command writes a run or prints metrics.

Freeze a deterministic subset (needs network):

```sh
make freeze-subset DATASET=swebench_lite SEED=0 SIZE=50 OUT=configs/experiments/subset.yaml
```

Optional `SKELETON=1` writes a full experiment skeleton with placeholder model
fields. Do not treat that skeleton as a finished baseline config.

`make db-up` starts the local Postgres described in `docker-compose.yml`.
Copy `.env.example` to `.env` when a later milestone needs the database URL
or provider keys. Those values are runtime settings and are not part of the
config hash.
