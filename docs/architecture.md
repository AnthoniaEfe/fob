# Architecture

M0 is the scaffold. Later milestones fill the packages below. Public protocols
(`LLMClient`, `Sandbox`, `Tool`, `Agent`, `TraceRecorder`) are not defined yet;
they will be published with the milestone that first implements them.

## Packages

```
src/sweagent_lab/
  config/     experiment identity, runtime settings, config hash
  eval/       M7 runner. M0 only validates a config and prints its hash
  analysis/   M9 reports. M0 only validates a config and prints its hash
```

Planned and not yet created: `data/`, `sandbox/`, `tools/`, `llm/`, `agent/`,
`tracing/`, `db/`, `api/`. Phase 2 reuses the tool layer and the LLM layer
verbatim. Those seams stay empty until their milestones.

## Experiment config vs runtime config

`ExperimentConfig` is the hashed identity of a run: schema version, name, seed,
model provider and id, temperature, max output tokens, prompt version, dataset
name, subset seed, ordered instance ids, and budgets (steps, USD, wall time).
There are no defaults. A missing key is a validation error.

`RuntimeConfig` comes from the environment and an optional `.env`: database
URL, provider API keys, cache directory, output directory, and parallelism.
Those values are not inputs to the hash. Git SHA, timestamps, and run ids are
also outside the hash. M6 stores them beside it.

`instance_ids` may be empty in M0. Order is significant and is not sorted.
M1 must refuse to launch a run whose frozen instance-id list is empty.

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

The agent must never see the gold patch, `FAIL_TO_PASS`, `PASS_TO_PASS`, or
`hints_text`. M1 adds the agent-visible view and the test that enforces this.
Resolve labels come only from the official SWE-bench harness.

## Local Postgres

`docker-compose.yml` runs Postgres 16 Alpine for later milestones. The image
is pinned by the multi-arch index digest recorded in
`docs/devlog.md`. `make setup` does not start it. Dev credentials in the
compose file are for local use.
