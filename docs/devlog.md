# Devlog

## 2026-12-17 — OfflineSandbox bwrap `/tmp` mount order (CI fix)

- Linux CI failed OfflineSandbox `git init` with
  `bwrap: Can't chdir to /tmp/pytest-of-runner/.../testbed` because
  `_linux_bwrap_argv` applied `--tmpfs /tmp` *after* binding the workspace
  under `/tmp`, hiding it (later mounts win).
- Fix: bind/chdir the workspace *after* `--tmpfs /tmp`. Host `/tmp` stays
  hidden; pytest workspaces under `/tmp` remain visible.
- Regression: `tests/test_sandbox_offline_confine.py::test_linux_bwrap_binds_workspace_after_tmpfs`.

## 2026-12-17 — P2-M2 LangGraph orchestrator + Coordinator

- Added `orchestration/langgraph_impl/`: pure `coordinator` (zero LLM),
  `nodes`/`graph` (StateGraph), `checkpoint` (MemorySaver + Postgres context),
  `LangGraphOrchestrator`, ScriptedRole stubs for path tests.
- Added `orchestration/factory.py` (`single` → SingleAgent; `multi3`/`multi5` → LangGraph).
- Variant topologies `multi3` / `multi5` + YAML configs; loop caps
  `max_dev_test_iters` / `max_review_rounds` → `dev_test_cap` / `review_cap`.
- Assumptions (approved): multi3 skips Researcher+Reviewer; resume via
  checkpointer+`thread_id` (Protocol `run` unchanged); `max_plan_revisions`
  hashed but unused in M2 graph; eval default stays single; roles are stubs
  until P2-M5; CI uses MemorySaver (`@pytest.mark.services` for Postgres).

### Acceptance criteria evidence

| Criterion | Evidence |
| --- | --- |
| Success path | `tests/test_langgraph_paths.py::test_success_path_multi5` (+ multi3 skip) |
| Test-fail loop | `test_test_fail_loop_then_pass` |
| Review-reject loop | `test_review_reject_then_approve` |
| Caps | `test_dev_test_cap`, `test_review_cap` |
| Budget exhaustion | `test_budget_exhaustion_mid_graph` |
| Orchestrator contract | `tests/test_orchestrator_contract.py` |
| Kill-and-resume | `tests/test_langgraph_resume.py::test_kill_and_resume_memory_checkpointer` |
| langgraph import boundary | `test_import_boundary_no_langgraph_outside_impl` |

### Commands

```
make lint       # exit 0
make typecheck  # exit 0; 140 source files
make test       # exit 0; 133 passed, 8 deselected
```

## 2026-12-16 — P2-M1 multi-agent core abstractions

- Added `agents/`: `Role` Protocol, handoff/plan/context/test/review schemas,
  least-privilege `toolsets`, `resolve_role_model`, `RoleAccounting`.
- Added `orchestration/state.py` (`InstanceState` blackboard).
- Extended `SharedBudget` (sticky refuse, `tokens_used`); `llm/budgeted.py`
  (`BudgetedLLMClient` charges shared ledger + per-role usage).
- Extended `VariantConfig`: `roles_enabled`, `role_models`, `toolset_profile`,
  `routing_mode=rule`, loop-cap fields (enforced in later milestones).
- Assumptions: blackboard slots optional until M5; no `max_tokens` ceiling on
  `BudgetConfig` (hash-stable); Tester path rule is `path_allowed_for_tester`;
  topology stays `single` until M2; Coordinator is not a Role.

### Acceptance criteria evidence

| Criterion | Evidence |
| --- | --- |
| Budget enforcement across roles | `tests/test_shared_budget_roles.py` |
| Schema validation | `tests/test_role_schemas.py` |
| Least-privilege toolsets | `tests/test_toolset_policies.py` |
| Per-role accounting + trace role attribution | `tests/test_role_accounting.py` |
| Phase 1 / P2-M0 regression | full suite incl. `test_orchestrator_matches_react_agent` |

### Commands

```
make lint       # exit 0
make typecheck  # exit 0; 128 source files
make test       # exit 0; 113 passed, 7 deselected
```

## 2026-12-16 — Discover fail-closed + SQL recorder default

- `discover_runs` raises `DiscoverError` on corrupt/incomplete `run_meta.json`
  (other-experiment incomplete meta may still be skipped when positively named).
- Analysis CLI catches `DiscoverError` and exits 2.
- Eval and analysis CLIs default `--recorder sql` (DB). JSONL is opt-in.
- Assumption: research reproduction uses Postgres (`make db-up`) or an explicit
  `DATABASE_URL` (sqlite allowed for local/CI); `RECORDER=jsonl` remains available.

### Commands

```
make lint       # exit 0
make typecheck  # exit 0; 115 source files
make test       # exit 0; 96 passed, 7 deselected
```

## 2026-12-16 — Analysis fail-closed on unreconstructable runs

- `make report` / analysis CLI no longer soft-skips discovered runs that
  raise `KeyError` on reconstruct. Prints the run_id + meta path and exits 2.
- Assumption: partial pooled reports hide missing seeds; fail closed instead.

### Commands

```
make lint       # exit 0
make typecheck  # exit 0; 115 source files
make test       # exit 0; 92 passed, 7 deselected
```

## 2026-12-16 — Resolve labels only from official harness

- Research-validity: offline default no longer writes FakeHarness
  `resolved=True/False` into metrics. Added `UnlabeledHarness` (`resolved=None`).
- `FakeHarness` kept as a test helper; smoke signal only in
  `meta.smoke_nonempty_patch`, never as a research resolve label.
- Live path unchanged: `OfficialHarness`.
- Regenerated `docs/baseline_report.md` (pooled resolve_rate=0.0 unlabeled).
- Assumption: offline FakeLLM pilots remain for agent/plumbing CI; published
  resolve rates require `MODE=live` + official SWE-bench harness.

### Commands

```
make lint       # exit 0
make typecheck  # exit 0; 115 source files
make test       # exit 0; 91 passed, 7 deselected
make run-baseline CONFIG=configs/experiments/baseline_v1.yaml SEEDS="0 1 2"
make report CONFIG=configs/experiments/baseline_v1.yaml  # pooled_resolve_rate=0.0
```

## 2026-12-16 — API keys never enter the sandbox

- DockerSandbox now passes `environment={}` on `containers.create` and
  agent-facing `exec_run` / host-timeout exec (constant `EMPTY_CONTAINER_ENV`).
- Offline path already scrubbed via `host_exec.minimal_environ` (prior fix).
- Unit tests assert empty env on create/exec and that a planted
  `OPENAI_API_KEY` never appears in create kwargs.

### Commands

```
make lint       # exit 0
make typecheck  # exit 0; 115 source files
make test       # exit 0; 89 passed, 7 deselected
```

## 2026-12-16 — OfflineSandbox shell confinement (leakage fix)

- Research-validity: offline/FakeSandbox `exec` inherited host env and could
  `cat` host gold fixtures. Fixed fail-closed via `sandbox/host_exec.py`.
- Scrubbed env (`minimal_environ`): no host `*KEY*` / secrets; `HOME`/`TMPDIR`
  rooted at the workspace.
- FS jail: Darwin `sandbox-exec` seatbelt; Linux `bwrap` (CI installs
  bubblewrap). Missing backend raises `SandboxError` (no unconfined fallback).
- `FakeSandbox` is now an alias of `OfflineSandbox` so tests share the boundary.
- Assumption: Docker remains the live production boundary; offline jail exists
  so FakeLLM/real-model offline pilots cannot see gold or API keys.

### Commands

```
make lint       # exit 0
make typecheck  # exit 0; 115 source files
make test       # exit 0; 88 passed, 7 deselected
```

## 2026-12-16 — P2-M0 freeze, seams, regression

- Added `orchestration/`: `Orchestrator` Protocol, `SharedBudget`, `RunResult`,
  `SingleAgentOrchestrator` wrapping Phase 1 `ReActAgent`.
- Added `experiments/`: `VariantConfig` (topology=`single` only), hash helper,
  YAML loader; `configs/variants/single.yaml`.
- Alembic `20261216_0002`: `agent_role` / `graph_node` on steps, llm_calls,
  tool_calls (defaults `single` / `single_agent`); `variant_config_hash` on runs.
- TraceRecorder APIs accept role/node kwargs; ReActAgent + eval runner tag them.
- Eval `_run_one_instance` uses `SingleAgentOrchestrator` + `SharedBudget`.
- Assumption: `phase1-baseline` tag was not present in this clone at implement
  time (`git tag -l phase1*` empty); freeze remains a git op for the user.
- Live 5-instance smoke is a skip-gated hook until a real Lite subset config exists.

### Acceptance criteria evidence

| Criterion | Evidence |
| --- | --- |
| FakeLLM identical via Orchestrator | `tests/test_orchestrator_single.py::test_orchestrator_matches_react_agent` |
| Live 5-instance smoke | `tests/test_orchestrator_live_smoke.py` (skip-gated) |
| Phase 1 tests pass | `make test` → 83 passed, 7 deselected |

### Commands

```
make lint       # exit 0
make typecheck  # exit 0; 113 source files
make test       # exit 0; 83 passed, 7 deselected
```

## 2026-12-15 — M9 baseline experiment + report

- Added `src/sweagent_lab/analysis/`: discover runs, reconstruct metrics from
  TraceRecorder, pool multi-seed results, render `docs/baseline_report.md`,
  export `failures.csv` (category/root_cause/notes blank for manual taxonomy).
- Published-numbers section cites external papers/leaderboard with caveats;
  contains no fabricated platform results.
- Eval CLI `--seed` override + `make run-baseline SEEDS="0 1 2"`.
- `make report CONFIG=…` regenerates all report numbers from traces (JSONL default).
- Offline pilot: 3 seeds × 5 synthetic instances (FakeLLM/FakeHarness). Live
  Lite/Verified baseline requires a new frozen config + `MODE=live`.

### Acceptance criteria evidence

| Criterion | Evidence |
| --- | --- |
| Numbers regenerate via `make report` | exit 0; `docs/baseline_report.md` from recorder reconstruct |
| README one-command reproduction | README “Reproduce” section |

### Commands

```
make lint       # exit 0
make typecheck  # exit 0; 100 source files
make test       # exit 0; 74 passed, 6 deselected
make run-baseline CONFIG=configs/experiments/baseline_v1.yaml SEEDS="0 1 2"
make report CONFIG=configs/experiments/baseline_v1.yaml
```

## 2026-12-15 — M8 FastAPI service

- Added `src/sweagent_lab/api/` with FastAPI app factory, Pydantic schemas,
  in-memory `RunStore`, and a daemon-thread `BackgroundWorker` (no Celery).
- Endpoints: `POST /runs` (202 queued), `GET /runs`, `GET /runs/{id}` (status +
  metrics), `GET /runs/{id}/instances/{iid}` (reconstructed trace), `GET /health`.
- OpenAPI via FastAPI (`/docs`, `/openapi.json`). Serve with `make serve-api`.
- Eval runner accepts optional pre-registered `run_id` for API submission.
- Tests use `TestClient` + shared `JsonlTraceRecorder` + offline mode.
- Assumption: API runs on the host (`uvicorn`); compose stays Postgres-only
  for M8 (containerized API image deferred).

### Acceptance criteria evidence

| Criterion | Evidence |
| --- | --- |
| API tests pass | `tests/test_api.py` (4 tests) |
| Submit + inspect via HTTP | `test_submit_list_inspect_run` — POST → poll GET → instance trace |

### Commands

```
make lint       # exit 0
make typecheck  # exit 0; 93 source files
make test       # exit 0; 72 passed, 6 deselected
```

## 2026-12-15 — M7 evaluation harness

- Added eval runner: parallelism, per-instance isolation, resumability
  (`run_meta.json` + skip completed instance IDs), failure capture.
- Predictions JSONL (`instance_id`, `model_name_or_path`, `model_patch`).
- Harness protocol: `OfficialHarness` shells to
  `python -m swebench.harness.run_evaluation`; `FakeHarness` for offline
  (non-empty patch ⇒ resolved). Resolve labels only from harness results
  stored via `TraceRecorder.record_eval_result`.
- Metrics: resolve rate + bootstrap 95% CI (10k resamples, seed 0),
  cost/instance, cost/resolved, mean/median calls, tokens, wall time,
  termination-reason breakdown → `metrics.json` + `metrics.md`.
- Pilot config: `configs/experiments/baseline_v1.yaml` (5 synthetic IDs) +
  `tests/fixtures/pilot_5.json`. Default CLI mode is `offline`.
- `OfflineSandbox` in `sandbox/offline.py` for pilot/tests.

### Acceptance criteria evidence

| Criterion | Evidence |
| --- | --- |
| `make run-eval CONFIG=configs/experiments/baseline_v1.yaml` e2e + metrics | exit 0; wrote metrics.json + metrics.md; resolve_rate=1.0 (5/5 FakeHarness) |
| Tests | `tests/test_eval_runner.py`, `tests/test_eval_metrics.py` |

### Commands

```
make lint       # exit 0
make typecheck  # exit 0; 85 source files
make test       # exit 0; 68 passed, 6 deselected
make run-eval CONFIG=configs/experiments/baseline_v1.yaml  # exit 0
```

Assumption: pilot uses synthetic instance IDs + FakeHarness so CI/dev can
meet the acceptance command without Docker/HF/API. Live scoring requires
`MODE=live`, real Lite/Verified IDs, and the official swebench package.

## 2026-12-15 — M6 tracing + storage

- Added `src/sweagent_lab/db/` (SQLAlchemy models + session helpers) and
  `src/sweagent_lab/tracing/` (`TraceRecorder`, `PostgresTraceRecorder`,
  `JsonlTraceRecorder`, cost/call query, `finish_from_agent_result`).
- Schema: `runs`, `run_instances`, `steps`, `llm_calls`, `tool_calls`,
  `eval_results`. Alembic revision `20261215_0001`; `make migrate`.
- Offline tests use SQLite `create_all` + JSONL (no live Postgres required).
- `ReActAgent` optionally takes `recorder` + `run_instance_id` and records
  every LLM/tool step; messages, tokens, cost, latency, termination reason
  are stored.
- Deps: `sqlalchemy>=2`, `alembic>=1.14`, `psycopg[binary]>=3`.

### Acceptance criteria evidence

| Criterion | Evidence |
| --- | --- |
| Run fully reconstructable | `tests/test_tracing.py::test_postgres_sqlite_reconstruct_and_cost_match` (+ JSONL twin) |
| Query cost/call totals match logged | `query_run_cost_totals` in those tests; CLI `python -m sweagent_lab.tracing` |

### Commands

```
make lint       # exit 0
make typecheck  # exit 0; 75 source files
make test       # exit 0; 65 passed, 6 deselected
```

## 2026-12-15 — M5 single-agent baseline

- Added `src/sweagent_lab/agent/` with `ReActAgent`, `AgentResult`, context
  compression, and `prompts/react_v1.md` (explore → minimal edit → test →
  submit).
- Budget guards from `BudgetConfig`; malformed tool-call retry cap; patch via
  `sandbox.get_diff()` on termination.
- Acceptance: `tests/test_agent_react.py::test_react_e2e_produces_patch`
  (FakeLLMClient + FakeSandbox). Live 2-instance smoke is skip-gated
  (`@pytest.mark.live` + `@pytest.mark.docker`).
- Traces are in-memory on `AgentResult` until M6 TraceRecorder.

### Commands

```
make lint       # exit 0
make typecheck  # exit 0; 64 source files
make test       # exit 0; 63 passed, 6 deselected
```

## 2026-12-15 — M4 LLM layer

- Added `src/sweagent_lab/llm/` with `LLMClient`, `OpenAILLMClient`,
  `FakeLLMClient`, disk cache, retry/backoff, and `compute_cost_usd`.
- Live provider in M4: OpenAI only. Gemini/Anthropic factory paths raise
  `NotImplementedError`.
- Cost table: required `input_usd_per_1m_tokens` /
  `output_usd_per_1m_tokens` on `ModelConfig` (hashed). Fixtures + golden hash
  updated to
  `sha256:f061932ff0494e4ce3c82088455fa667d673d7c93f4793f07d7d390dff412175`.
- Trace seam: optional `on_call` callback only (Postgres TraceRecorder is M6).
- Dependency: `openai` (pinned via uv).

### Acceptance criteria evidence

| Criterion | Evidence |
| --- | --- |
| Retry / backoff | `tests/test_llm_retry.py` (injected sleeper, flaky transport) |
| Cache hit/miss | `tests/test_llm_cache.py` |
| Cost math | `tests/test_llm_pricing.py` + cache cost assertion |
| FakeLLMClient scripting | `tests/test_llm_fake.py` |

### Commands

```
make lint       # exit 0
make typecheck  # exit 0; 56 source files
make test       # exit 0; 57 passed, 5 deselected
```

## 2026-12-15 — M3 tool layer

- Added `src/sweagent_lab/tools/` with `Tool` / `ToolResult`, `ToolLimits`,
  `ToolRegistry`, `build_default_registry`, and nine sandbox-backed tools.
- Spec defaults: single `grep` tool; char truncation (not tokens);
  `run_tests(command=...)` only (no gold test lists); `edit_file` requires
  exactly one `old_str` match; `submit` returns diff + `submitted=true`.
- No `ExperimentConfig` / hash schema change (`ToolLimits` is non-hashed).
- Offline coverage via `tests/fake_sandbox.py`; leakage AST guard in
  `tests/test_tools_leakage.py`; docker smoke in `tests/test_tools_docker.py`.

### Commands

```
make lint       # exit 0
make typecheck  # exit 0; 40 source files
make test       # exit 0; 44 passed, 4 deselected
```

## 2026-12-12 — M2 sandbox

- Added `src/sweagent_lab/sandbox/` with `Sandbox` protocol, `ExecResult`,
  `SandboxResources`, `swebench_image_name`, and `DockerSandbox`.
- Image naming: `docker.io/swebench/sweb.eval.x86_64.<id __→_1776_>:latest`.
  Workspace `/testbed`; `network_mode=none`; mem/cpu/pids limits; platform
  `linux/amd64`. Context manager + `atexit` cleanup; `stop` idempotent.
- Dependency: `docker>=7.2.0` (+ `types-docker` in dev).
- Offline unit tests mock the Docker client (lifecycle, path escape, no-network
  create kwargs). Integration: `tests/test_sandbox_docker.py` on
  `django__django-11099` and `sympy__sympy-20590` (`@pytest.mark.docker`).
- `make test-docker` runs docker-marked tests. Default `make test` still
  deselects them.

### Acceptance criteria evidence

| Criterion | Evidence |
| --- | --- |
| `start` / `exec` / read-write / `get_diff` / `stop` | Implemented in `DockerSandbox`; covered by mocked unit test |
| One container / instance, SWE-bench image, base_commit | Image helper + `git reset --hard` on start |
| Resource limits, no network | `network_mode=none`, `mem_limit`, `nano_cpus`, `pids_limit` asserted in unit test |
| Context manager + crash-safe cleanup | `__exit__` + `atexit` WeakSet cleanup; unit test asserts stop/remove |
| Integration on 2 real instances | Test present; **skipped here** (`2 skipped`) — Docker CLI/engine not installed on this machine |

### Commands

```
make setup       # exit 0
make lint        # exit 0
make typecheck   # exit 0; 25 source files
make test        # exit 0; 30 passed, 3 deselected
make test-docker # exit 0; 2 skipped (no Docker engine)
```

Blocker for full acceptance: install Docker (and amd64 emulation on arm64) then
re-run `make test-docker`.

## 2026-12-12 — M1 data layer + leakage guard

- Added `src/sweagent_lab/data/` with `Instance`, `AgentTask`, `to_agent_task`,
  HF loader via pinned `datasets==5.2.0`, deterministic `select_instance_ids`,
  `require_frozen_subset`, and `resolve_instances`.
- HF mapping: `swebench_lite` → `SWE-bench/SWE-bench_Lite`,
  `swebench_verified` → `SWE-bench/SWE-bench_Verified`, split `test`.
- `AgentTask` includes `instance_id` plus `repo`, `base_commit`,
  `problem_statement`. Forbidden on the agent view: `patch`, `test_patch`,
  `hints_text`, `FAIL_TO_PASS`, `PASS_TO_PASS`.
- `run_config_check` now calls `require_frozen_subset` (empty/duplicate IDs
  fail). Schema still allows empty `instance_ids` for draft hashing.
- Freeze CLI: `python -m sweagent_lab.data freeze ...` and
  `make freeze-subset DATASET=... SEED=... SIZE=... OUT=...`. No baseline YAML
  committed (Lite|Verified size, model, budget still unset).
- Default `make test` deselects `@pytest.mark.network`, `docker`, and `live`.
- Golden config hash unchanged:
  `sha256:9a60891458166ac7cc7168ca13e613e6a536dcd1816d5bb9d0e9b6fa311ff0a4`.

### Acceptance commands

```
make setup      # exit 0
make lint       # exit 0
make typecheck  # exit 0; mypy --strict, 17 source files
make test       # exit 0; 26 passed, 1 deselected (network)
```

Leakage coverage: `tests/test_leakage_guard.py`.

## 2026-12-10 — M0 scaffolding

- Tooling is uv, not Poetry. The lockfile is `uv.lock`. CI installs with
  `uv sync --frozen --all-groups`.
- The interpreter pin is CPython 3.11 (`.python-version` and CI).
  `requires-python` is `>=3.11`. This machine resolved 3.11.18 via uv 0.13.13.
- `ExperimentConfig` has no defaults, so a later code default cannot change
  the hash of an existing file. `model_id` needs
  `protected_namespaces=()` because Pydantic otherwise treats the `model_`
  prefix as reserved.
- `RuntimeConfig` (database URL, API keys, cache dir, output dir, parallelism)
  is loaded from the environment and is not hashed.
- Config hash: `sha256:` + SHA-256 of
  `json.dumps(model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=True)`.
  Stdlib `json` only. `schema_version` is `1` and is inside the payload.
  The schema is provisional until the first real experiment config is committed.
- Golden hash for `tests/fixtures/experiment_min.yaml`:
  `sha256:9a60891458166ac7cc7168ca13e613e6a536dcd1816d5bb9d0e9b6fa311ff0a4`.
  Independently checked with `hashlib.sha256` over the canonical JSON bytes.
- Dataset, model, and dollar budget are unset. `configs/experiments/` has no
  baseline file.
- `make run-eval` and `make report` validate a config and print its hash.
  They do not start a run or write metrics. Exit 2 when `CONFIG` is unset.
- Postgres image:
  `postgres:16-alpine@sha256:a0aa83bb6b608d6d3471e79745b6be0fd25f09d1ae6a2ad87bb4b0074816ffbf`.
  That is the multi-arch index digest from
  `docker-library/repo-info` `repos/postgres/remote/16-alpine.md`, fetched via
  the GitHub API on 2026-12-10. Docker Hub timed out from this environment and
  the Docker CLI is not installed, so the digest was not confirmed with
  `docker pull`.
- `astral-sh/setup-uv` `v6` is not a published release (GitHub API 404 on
  2026-12-10). CI pins `v10.4.2` at
  `36300bab3f61b84e19f32b6bd26b7897f3c7e951`. `actions/checkout` `v4` is pinned
  at `11d5960a326750d5838078e36cf38b85af677262`.

### Acceptance commands

Run on this machine after `make setup` (exit 0):

```
make lint       # exit 0. ruff check passed. 15 files already formatted.
make typecheck  # exit 0. mypy --strict, no issues in 10 source files.
make test       # exit 0. 11 passed.
```

`make run-eval` and `make report` without `CONFIG` exited 2. With
`CONFIG=tests/fixtures/experiment_min.yaml` both printed the golden hash and
exited 0.

GitHub Actions has not run yet. The workflow file is
`.github/workflows/ci.yml`.
