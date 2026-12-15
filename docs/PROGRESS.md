# Progress

## Current

M9 Baseline experiment + report is complete. Phase 1 milestones M0–M9 are done.

## M9 evidence (2026-12-15)

- `make lint` exited 0
- `make typecheck` exited 0 (`mypy --strict`, 100 source files)
- `make test` exited 0 (`74 passed, 6 deselected`)
- `make run-baseline CONFIG=configs/experiments/baseline_v1.yaml SEEDS="0 1 2"` exited 0
- `make report CONFIG=configs/experiments/baseline_v1.yaml` exited 0
  - regenerated `docs/baseline_report.md` from traces (3 seeds, pooled resolve_rate=1.0)
  - `docs/baseline_report.json`, `outputs/baseline_v1/failures.csv`

Acceptance:

1. All numbers regenerate from storage via `make report` — analysis reconstructs
   runs from TraceRecorder (JSONL/SQL); report states “regenerated from stored traces”
2. README one-command reproduction section — see README “Reproduce”

Also: per-seed + pooled tables, bootstrap CIs, cost/termination breakdown,
published-number sanity section (external refs + caveats), failure CSV taxonomy columns.

## M8 evidence (2026-12-15)

- `make lint` exited 0
- `make typecheck` exited 0 (`mypy --strict`, 93 source files)
- `make test` exited 0 (`72 passed, 6 deselected`)

Acceptance:

1. API tests pass — `tests/test_api.py`
2. Run submitted and inspected via HTTP — `test_submit_list_inspect_run`

## M7 evidence (2026-12-15)

- `make run-eval CONFIG=configs/experiments/baseline_v1.yaml` exited 0
- Offline FakeHarness pilot; live path documented

## Milestones

- M0 Scaffolding: done
- M1 Data layer and leakage guard: done
- M2 Sandbox: implemented; docker integration pending machine with Docker
- M3 Tool layer: done
- M4 LLM layer: done
- M5 Single-agent baseline: done
- M6 Tracing and storage: done
- M7 Evaluation harness: done
- M8 FastAPI service: done
- M9 Baseline experiment and report: done



##PHASE 2
