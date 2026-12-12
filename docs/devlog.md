# Devlog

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
