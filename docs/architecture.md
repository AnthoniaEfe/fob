# Architecture

Public protocols: `Sandbox` (M2), `Tool` (M3), `LLMClient` (M4), `Agent` (M5),
`TraceRecorder` (M6), `Orchestrator` (P2-M0). FastAPI (`api/`) is M8.

## Packages

```
src/sweagent_lab/
  config/     experiment identity, runtime settings, config hash
  data/       SWE-bench loader, Instance / AgentTask, subset freeze
  sandbox/    Sandbox protocol, DockerSandbox, SWE-bench image naming
  tools/      Tool protocol, registry, nine sandbox-backed tools
  llm/        LLMClient, OpenAI + Fake clients, cache, retry, pricing
  agent/      ReActAgent, budgets, context truncation, prompts
  tracing/    TraceRecorder, Postgres + JSONL recorders, cost query
  db/         SQLAlchemy models + session helpers (Alembic migrations)
  eval/       runner, predictions export, harness adapters, metrics/report
  api/        FastAPI: submit/list/inspect runs (background worker)
  analysis/   regenerate baseline report + failure CSV from traces
  orchestration/  Orchestrator Protocol, SharedBudget, SingleAgentOrchestrator
  experiments/    VariantConfig (Phase 2 ablations; P2-M0: single only)
```

Phase 2 reuses the tool layer and the LLM layer verbatim.

## Experiment config vs runtime config

`ExperimentConfig` is the hashed identity of a run: schema version, name, seed,
model provider and id, temperature, max output tokens, input/output USD per 1M
tokens, prompt version, dataset name, subset seed, ordered instance ids, and
budgets (steps, USD, wall time). There are no defaults. A missing key is a
validation error.

`RuntimeConfig` comes from the environment and an optional `.env`: database
URL, provider API keys, cache directory, output directory, and parallelism.
Those values are not inputs to the hash. Git SHA, timestamps, and run ids are
also outside the hash. M6 stores them beside it.

`instance_ids` may be empty at the schema level so incomplete drafts can still
be hashed. Order is significant and is not sorted. `require_frozen_subset`
rejects empty or duplicate lists; `make run-eval` / `make report` call it via
`run_config_check`.

## Data layer

Hugging Face repos:

- `swebench_lite` → `SWE-bench/SWE-bench_Lite` (split `test`)
- `swebench_verified` → `SWE-bench/SWE-bench_Verified` (split `test`)

`Instance` holds the full row, including gold `patch`, `test_patch`,
`hints_text`, `FAIL_TO_PASS`, and `PASS_TO_PASS`. `to_agent_task` is the sole
conversion to `AgentTask` (`instance_id`, `repo`, `base_commit`,
`problem_statement`). Forbidden fields never appear on `AgentTask`.

Subset selection sorts the ID universe, then
`random.Random(subset_seed).sample(size)`. Freeze with
`make freeze-subset DATASET=... SEED=... SIZE=... OUT=...` (needs network).
`configs/experiments/baseline_v1.yaml` is the M7 5-instance offline pilot
(synthetic `pilot__*` IDs + `tests/fixtures/pilot_5.json`). Replace with a
versioned config of real Lite/Verified IDs before live scoring.

## Sandbox

`DockerSandbox` runs one container per `Instance`:

- Image: `docker.io/swebench/sweb.eval.x86_64.<id with __ → _1776_>:latest`
- Workspace: `/testbed`, reset to `base_commit` on start
- `network_mode=none`; CPU / memory / pids limits via `SandboxResources`
- API: `start`, `exec` (timeout), `read_file`, `write_file`, `get_diff`, `stop`
- Context manager + `atexit` best-effort cleanup; `stop` is idempotent
- Platform default `linux/amd64` (published SWE-bench eval images)

`get_diff` temporarily `git add -A`, reads `git diff --cached`, then
`git reset`. Paths are validated under `/testbed`.

Docker integration tests are `@pytest.mark.docker` (`make test-docker`).

## Tools

`build_default_registry(sandbox)` registers nine tools that call only the
`Sandbox` protocol and return `ToolResult(ok, output, error, truncated)` —
they never raise into the agent loop:

`read_file`, `edit_file` (exact unique `str_replace`), `create_file`,
`list_dir`, `grep`, `run_command`, `run_tests`, `git_diff`, `submit`.

`ToolLimits` (not hashed): default `max_output_chars=20000` with marker
`...[truncated]...`; command/test timeouts. `run_tests` takes an agent-supplied
command and never reads gold `FAIL_TO_PASS` / `PASS_TO_PASS`. `list_schemas()`
emits OpenAI function-calling JSON for M4.

Offline tests use `tests/fake_sandbox.py` (temp git repo). Docker smoke is
`tests/test_tools_docker.py` (`@pytest.mark.docker`).

## LLM

`LLMClient.complete(messages, tools=...)` returns `LLMResponse` with usage,
`cost_usd`, latency, optional `tool_calls`, and `cached`. Live path in M4 is
OpenAI only (`build_llm_client`); Gemini/Anthropic raise `NotImplementedError`.
`FakeLLMClient` scripts responses for tests. Disk cache under
`cache_dir/llm`; retry with exponential backoff on timeouts/429/5xx. Cost =
usage × `ModelConfig` per-1M USD rates. Optional `on_call` callback is the
trace seam until M6.

## Agent

`ReActAgent` loads `prompts/react_v1.md`, builds messages from `AgentTask`
(never gold fields), and loops: LLM complete with tool schemas → dispatch
tools → append observations. Stops on `submit`, or budget limits
(`max_steps` / `max_usd` / `max_wall_seconds`), or a malformed-tool-call
retry cap. Old tool observations are truncated with an explicit marker;
system + task messages are never dropped. Final `patch` comes from
`sandbox.get_diff()`. Optional `recorder` + `run_instance_id` persist LLM/tool
steps via `TraceRecorder` during the loop; callers finish the instance with
`finish_from_agent_result`.

## Tracing + storage

Schema (Alembic `20261215_0001`): `runs`, `run_instances`, `steps`,
`llm_calls`, `tool_calls`, `eval_results`.
`PostgresTraceRecorder` uses SQLAlchemy sessions (Postgres in prod; SQLite
`create_all` in offline tests). `JsonlTraceRecorder` appends typed events under
a directory. Reconstruction rebuilds instances with step / LLM / tool detail.
`python -m sweagent_lab.tracing --run-id …` prints logged vs summed cost and
call totals (`make migrate` applies Alembic to `RuntimeConfig.database_url`).

## Evaluation

`make run-eval CONFIG=…` loads a frozen experiment, runs `ReActAgent` per
instance (ThreadPoolExecutor parallelism), exports SWE-bench predictions
JSONL, invokes a `Harness`, stores resolve labels, and writes `metrics.json`
+ `metrics.md` under `outputs/<name>/<hash12>/seed_<n>/`. Default `--mode
offline` uses FakeLLM + OfflineSandbox + UnlabeledHarness + optional
`--instances-json`. `--mode live` uses DockerSandbox + provider LLM +
`OfficialHarness`. Runs resume via `run_meta.json` (skip completed IDs).
Bootstrap CIs: 10 000 resamples, seed 0, percentile method.

## HTTP API

`create_app` / `create_production_app` expose OpenAPI. `POST /runs` validates a
frozen `ExperimentConfig`, registers a trace run, enqueues a background worker
job, and returns `202` with `run_id`. `GET /runs/{id}` returns status and
aggregate metrics when complete; `GET /runs/{id}/instances/{iid}` returns the
reconstructed instance trace. API default recorder is JSONL under
`output_dir/_api_traces`; production with a Postgres `DATABASE_URL` uses
`PostgresTraceRecorder`. Eval/report CLIs default to `--recorder sql` (DB).
Serve: `make serve-api` or `python -m sweagent_lab.api`.

## Orchestration (P2-M0)

`SingleAgentOrchestrator` implements `Orchestrator.run(task, sandbox, budget,
config)` and wraps `ReActAgent`. Traces carry `agent_role` / `graph_node`
(defaults `single` / `single_agent`). `SharedBudget` tracks matched per-instance
ceilings; `VariantConfig` is hashed separately from Phase 1 `ExperimentConfig`.
LangGraph imports are confined to `orchestration/langgraph_impl/`
(`LangGraphOrchestrator`, Coordinator edges, MemorySaver/Postgres checkpointer).

## Baseline report (M9)

`make run-baseline CONFIG=… SEEDS="0 1 2"` runs eval per seed (`--seed`).
`make report CONFIG=…` discovers `outputs/<experiment>/**/run_meta.json`,
reconstructs each run from the TraceRecorder, pools instance-level outcomes,
and writes `docs/baseline_report.md` (+ JSON sidecar) and
`outputs/<experiment>/failures.csv`. Numbers are never hand-edited.
Published comparison text is static literature references with caveats.

## Config hash

`schema_version` is `1` and is part of the payload. The algorithm is:

1. `payload = cfg.model_dump(mode="json")`
2. `raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")`
3. `sha256:` plus the hex SHA-256 of `raw`

`sort_keys` canonicalizes mappings only. List order is preserved. The
serializer is CPython's stdlib `json`. Changing it, or the canonicalization,
requires a new `schema_version`. The schema is provisional until the first
real experiment config is committed.

The pinned vector for `tests/fixtures/experiment_min.yaml` is
`sha256:f061932ff0494e4ce3c82088455fa667d673d7c93f4793f07d7d390dff412175`
(updated in M4 when USD rate fields were added to `ModelConfig`).

## Leakage

The agent must never see the gold patch, `test_patch`, `FAIL_TO_PASS`,
`PASS_TO_PASS`, or `hints_text`. The leakage unit test in
`tests/test_leakage_guard.py` enforces this on serialized `AgentTask` values.
Resolve labels come only from the official SWE-bench harness (M7).

## Local Postgres

`docker-compose.yml` runs Postgres 16 Alpine. The image is pinned by the
multi-arch index digest recorded in `docs/devlog.md`. `make setup` does not
start it; `make db-up` then `make migrate` applies the trace schema. Dev
credentials in the compose file are for local use.
