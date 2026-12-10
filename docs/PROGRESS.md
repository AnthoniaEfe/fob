# Progress

## Current

M0 Scaffolding is complete. M1 has not started.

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
- M1 Data layer and leakage guard: not started
- M2 Sandbox: not started
- M3 Tool layer: not started
- M4 LLM layer: not started
- M5 Single-agent baseline: not started
- M6 Tracing and storage: not started
- M7 Evaluation harness: not started
- M8 FastAPI service: not started
- M9 Baseline experiment and report: not started
