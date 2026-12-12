# Progress

## Current

M2 Sandbox is implemented. Full docker acceptance on 2 real instances was
**not** verified on this machine (Docker engine missing; tests skipped).
M3 has not started.

## M2 evidence (2026-12-12)

- `make setup` exited 0
- `make lint` exited 0
- `make typecheck` exited 0 (`mypy --strict`, 25 source files)
- `make test` exited 0 (`30 passed, 3 deselected`)
- `make test-docker` exited 0 (`2 skipped` — `docker_available()` is false)

Acceptance mapping:

1. API + limits + cleanup: covered by `tests/test_sandbox_unit.py`
2. Two real instances (`django__django-11099`, `sympy__sympy-20590`): test code
   in `tests/test_sandbox_docker.py`; not executed without Docker

## M1 evidence (2026-12-12)

Local commands after `make setup` (exit 0), CPython 3.11.18, `datasets==5.2.0`:

- `make lint` exited 0
- `make typecheck` exited 0 (`mypy --strict`, no issues in 17 source files)
- `make test` exited 0 (`26 passed, 1 deselected` — network marker)
- Leakage tests: `tests/test_leakage_guard.py` (keys-only + no gold markers)
- `make run-eval CONFIG=tests/fixtures/experiment_min.yaml` printed
  `sha256:9a60891458166ac7cc7168ca13e613e6a536dcd1816d5bb9d0e9b6fa311ff0a4`

No baseline experiment YAML committed. Dataset/size/model/budget placeholders
remain open.

## M0 evidence (2026-12-10)

Local commands, uv 0.13.13, CPython 3.11.18:

- `make setup` exited 0
- `make lint` exited 0 (ruff check passed; 15 files already formatted)
- `make typecheck` exited 0 (`mypy --strict`, no issues in 10 source files)
- `make test` exited 0 (11 passed)

`make run-eval` and `make report` without `CONFIG` exited 2. With the min
fixture they printed
`sha256:9a60891458166ac7cc7168ca13e613e6a536dcd1816d5bb9d0e9b6fa311ff0a4`
and exited 0.

GitHub Actions has not run from this machine. The workflow is
`.github/workflows/ci.yml`.

## Milestones

- M0 Scaffolding: done
- M1 Data layer and leakage guard: done
- M2 Sandbox: implemented; docker integration pending machine with Docker
- M3 Tool layer: not started
- M4 LLM layer: not started
- M5 Single-agent baseline: not started
- M6 Tracing and storage: not started
- M7 Evaluation harness: not started
- M8 FastAPI service: not started
- M9 Baseline experiment and report: not started
