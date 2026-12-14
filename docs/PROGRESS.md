# Progress

## Current

M5 Single-agent baseline is complete. M6 has not started.

## M5 evidence (2026-12-15)

- `make lint` exited 0
- `make typecheck` exited 0 (`mypy --strict`, 64 source files)
- `make test` exited 0 (`63 passed, 6 deselected`)

Acceptance:

1. E2E FakeLLMClient produces a patch — `tests/test_agent_react.py::test_react_e2e_produces_patch` (passed)
2. Live smoke on 2 instances — test hook present (`live`+`docker`); skipped without Docker/API key (not auto-run)

Also covered: max_steps termination, malformed args recovery, no-tool-call cap,
context truncation (`tests/test_agent_context.py`).

## M4 evidence (2026-12-15)

- `make lint` exited 0
- `make typecheck` exited 0 (`mypy --strict`, 56 source files)
- `make test` exited 0 (`57 passed, 5 deselected`)
- Acceptance: retry / cache / cost / FakeLLMClient scripting tests passed
- Config golden hash:
  `sha256:f061932ff0494e4ce3c82088455fa667d673d7c93f4793f07d7d390dff412175`

## Milestones

- M0 Scaffolding: done
- M1 Data layer and leakage guard: done
- M2 Sandbox: implemented; docker integration pending machine with Docker
- M3 Tool layer: done
- M4 LLM layer: done
- M5 Single-agent baseline: done
- M6 Tracing and storage: not started
- M7 Evaluation harness: not started
- M8 FastAPI service: not started
- M9 Baseline experiment and report: not started
