# Architecture

Public protocols still unpublished: `LLMClient`, `Tool`, `Agent`, `TraceRecorder`.
`Sandbox` is published with M2.

## Packages

```
src/sweagent_lab/
  config/     experiment identity, runtime settings, config hash
  data/       SWE-bench loader, Instance / AgentTask, subset freeze
  sandbox/    Sandbox protocol, DockerSandbox, SWE-bench image naming
  eval/       M7 runner. Currently validates a config and prints its hash
  analysis/   M9 reports. Currently validates a config and prints its hash
```

Planned and not yet created: `tools/`, `llm/`, `agent/`, `tracing/`, `db/`,
`api/`. Phase 2 reuses the tool layer and the LLM layer verbatim.

## Experiment config vs runtime config

`ExperimentConfig` is the hashed identity of a run: schema version, name, seed,
model provider and id, temperature, max output tokens, prompt version, dataset
name, subset seed, ordered instance ids, and budgets (steps, USD, wall time).
There are no defaults. A missing key is a validation error.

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
No baseline experiment YAML is committed until the Lite|Verified size, model,
and budget placeholders are chosen.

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
`sha256:9a60891458166ac7cc7168ca13e613e6a536dcd1816d5bb9d0e9b6fa311ff0a4`.

## Leakage

The agent must never see the gold patch, `test_patch`, `FAIL_TO_PASS`,
`PASS_TO_PASS`, or `hints_text`. The leakage unit test in
`tests/test_leakage_guard.py` enforces this on serialized `AgentTask` values.
Resolve labels come only from the official SWE-bench harness (M7).

## Local Postgres

`docker-compose.yml` runs Postgres 16 Alpine for later milestones. The image
is pinned by the multi-arch index digest recorded in
`docs/devlog.md`. `make setup` does not start it. Dev credentials in the
compose file are for local use.
