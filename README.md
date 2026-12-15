# sweagent-lab

Phase 1 foundation for measuring a single-agent baseline on SWE-bench.
Milestones through M9: packaging, CI, Postgres compose, config hash, SWE-bench
load/subset APIs, leakage guard, `DockerSandbox`, tools, LLM client,
`ReActAgent`, Postgres/JSONL traces, evaluation harness, FastAPI, and
regenerable baseline reports.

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

## Reproduce (one command sequence)

Offline 5-instance × 3-seed pilot and regenerable report (no Docker/API):

```sh
make setup && make lint && make test \
  && make db-up && make migrate \
  && make run-baseline CONFIG=configs/experiments/baseline_v1.yaml SEEDS="0 1 2" \
  && make report CONFIG=configs/experiments/baseline_v1.yaml
```

Eval/report default to `--recorder sql` (Postgres via `DATABASE_URL`). Opt into
JSONL with `RECORDER=jsonl`. For a local sqlite DB instead of Docker Postgres,
set `DATABASE_URL=sqlite:///outputs/pilot.db` before `run-baseline` / `report`.

This writes per-seed metrics under `outputs/baseline_v1/`, regenerates
`docs/baseline_report.md` (+ JSON sidecar) from the DB, and writes
`outputs/baseline_v1/failures.csv`. Re-run `make report` anytime; do not
hand-edit numbers in the report.

Live scoring: `MODE=live` (API key, Docker, real SWE-bench IDs, `swebench`
package). Cut a new versioned config with a frozen Lite/Verified subset first.

HTTP API (OpenAPI at `/docs`):

```sh
make serve-api
# POST /runs  GET /runs  GET /runs/{id}  GET /runs/{id}/instances/{iid}
```

Freeze a deterministic subset (needs network):

```sh
make freeze-subset DATASET=swebench_lite SEED=0 SIZE=50 OUT=configs/experiments/subset.yaml
```

Optional `SKELETON=1` writes a full experiment skeleton with placeholder model
fields. Do not treat that skeleton as a finished baseline config.

`make db-up` starts the local Postgres described in `docker-compose.yml`.
`make migrate` applies Alembic migrations (`RuntimeConfig.database_url` /
`.env`). Copy `.env.example` to `.env` for the database URL and provider keys.
Those values are runtime settings and are not part of the config hash.

Query logged vs summed cost/call totals for a stored run:

```sh
uv run python -m sweagent_lab.tracing --run-id <uuid>
# or: --jsonl-dir path/to/traces
```
