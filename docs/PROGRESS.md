# Progress

## Current

P2-M2 LangGraph orchestrator + deterministic Coordinator is complete. P2-M3 has not started.

## P2-M2 evidence (2026-12-17)

- `make lint` exited 0
- `make typecheck` exited 0 (`mypy --strict`, 140 source files)
- `make test` exited 0 (`133 passed, 8 deselected`)

Acceptance:

1. Success / test-fail-loop / review-reject / cap / budget-exhaustion paths — `tests/test_langgraph_paths.py`
2. Shared Orchestrator contract (SingleAgent + LangGraph) — `tests/test_orchestrator_contract.py`
3. Kill-and-resume from checkpoint — `tests/test_langgraph_resume.py::test_kill_and_resume_memory_checkpointer`
4. Coordinator (zero LLM) + import boundary — `tests/test_coordinator.py`, `test_import_boundary_no_langgraph_outside_impl`
5. Phase 1 / P2-M0 / P2-M1 regression — covered by full `make test` above

Also: `orchestration/langgraph_impl/`, `orchestration/factory.py`, `configs/variants/multi3.yaml` + `multi5.yaml`; CI uses MemorySaver; Postgres checkpointer behind `@pytest.mark.services`.

## P2-M1 evidence (2026-12-16)

- `make lint` exited 0
- `make typecheck` exited 0 (`mypy --strict`, 128 source files)
- `make test` exited 0 (`113 passed, 7 deselected`)

Acceptance:

1. Budget across roles — `tests/test_shared_budget_roles.py`
2. Schema validation — `tests/test_role_schemas.py`
3. Least-privilege toolsets — `tests/test_toolset_policies.py`
4. Per-role accounting + traces show role attribution — `tests/test_role_accounting.py`

Also: `InstanceState`, `BudgetedLLMClient`, `VariantConfig` role/routing/toolset flags.

## P2-M0 evidence (2026-12-16)

- `make lint` exited 0
- `make typecheck` exited 0 (`mypy --strict`, 113 source files)
- `make test` exited 0 (`83 passed, 7 deselected`) — includes full Phase 1 suite

Acceptance:

1. FakeLLM regression via new interface — `tests/test_orchestrator_single.py::test_orchestrator_matches_react_agent` (identical termination, patch, calls, cost, trace kinds)
2. Live 5-instance smoke within noise — hook `tests/test_orchestrator_live_smoke.py` (`live`+`docker`); skip-gated until frozen Lite IDs + keys/Docker
3. All Phase 1 tests pass — covered by `make test` above
4. Trace role/node columns — Alembic `20261216_0002`; `test_orchestrator_records_role_node`

Also: `SharedBudget`, `VariantConfig` + `configs/variants/single.yaml`, eval routes through `SingleAgentOrchestrator`.

## M9 evidence (2026-12-15)

- `make lint` exited 0
- `make typecheck` exited 0 (`mypy --strict`, 100 source files)
- `make test` exited 0 (`74 passed, 6 deselected`)
- `make run-baseline CONFIG=configs/experiments/baseline_v1.yaml SEEDS="0 1 2"` exited 0
- `make report CONFIG=configs/experiments/baseline_v1.yaml` exited 0
  - regenerated `docs/baseline_report.md` from traces (3 seeds; offline
    UnlabeledHarness → pooled resolve_rate=0.0 until MODE=live)
  - `docs/baseline_report.json`, `outputs/baseline_v1/failures.csv`

Acceptance:

1. All numbers regenerate from the DB via `make report` — analysis defaults to
   `--recorder sql`; JSONL remains opt-in. Report states “regenerated from stored traces”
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
- Offline UnlabeledHarness pilot (no resolve labels); live path documented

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



## Phase 2 milestones

- P2-M0 Freeze, seams, regression: done
- P2-M1 Multi-agent core abstractions: done
- P2-M2 LangGraph orchestrator + Coordinator: done
- P2-M3 Shared memory: not started
- P2-M4 Codebase understanding: not started
- P2-M5 Role agents: not started
- P2-M6 Reliability: not started
- P2-M7 Human approval checkpoints: not started
- P2-M8 Security hardening: not started
- P2-M9 Ablation framework: not started
- P2-M10 Pilot and freeze: not started
