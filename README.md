# SWE-Agent Lab

**A research platform for measuring whether multi-agent collaboration improves LLM-based software engineering, under matched tools and budgets.**

[![CI](https://github.com/AnthoniaEfe/fob/actions/workflows/ci.yml/badge.svg)](https://github.com/AnthoniaEfe/fob/actions)
![Python](https://img.shields.io/badge/python-3.11+-blue)
![License](https://img.shields.io/badge/license-MIT-green)

> Status: Phase 1 {{done}} · Phase 2 {{in progress}} · Phase 3 {{planned}} · Paper: {{planned}}

## Research question

> Does role specialization plus shared memory improve **resolve rate per dollar** over a single agent with the same tools, model, and budget?

Most public "AI dev team" projects are unmeasured demos. This one is built so every component can be switched off and its contribution measured on [SWE-bench](https://www.swebench.com/) with paired statistics.

## What's inside

| Area | Implementation |
|---|---|
| **Single-agent baseline** | ReAct agent, shared tool layer, budget guards (steps, USD, wall time, tokens) |
| **Multi-agent system** | Planner, Researcher, Developer, Tester, Reviewer; deterministic Coordinator (zero LLM calls) |
| **Orchestration** | LangGraph behind an `Orchestrator` protocol (swappable), Postgres checkpointing, resumable runs |
| **Shared memory** | `Null`, `Working` (Redis), `Episodic` (Postgres + pgvector); per-instance namespacing |
| **Codebase understanding** | tree-sitter repo map, symbol index, BM25 and semantic retrieval, cached per `(repo, base_commit)` |
| **Reliability** | Error-feedback retries, capped test and review loops, fallback to best patch, termination taxonomy |
| **Human-in-the-loop** | Approval checkpoint before patch finalization (`auto_approve`, `auto_reject_once`, `interactive` via API) |
| **Security** | No-network, non-root sandbox; no credentials in containers; secret scanning; prompt-injection tests |
| **Evaluation** | Official SWE-bench harness, seeded runs, bootstrap CIs, McNemar's test, matched-budget enforcement |
| **Observability** | Every LLM call, tool call, memory op, and handoff traced to PostgreSQL by role and node |

## Architecture

```mermaid
flowchart LR
    T[Task: repo + issue] --> P[Planner]
    P --> R[Researcher]
    R --> D[Developer]
    D --> Te[Tester]
    Te -- fail, capped --> D
    Te -- pass --> Rv[Reviewer]
    Rv -- reject, capped --> D
    Rv -- approve --> H{Human approval}
    H -- approve --> F[Final patch]
    H -- reject + comment --> D
    M[(Shared memory)] <-.-> P & R & D & Te & Rv
    I[(Code index)] -.-> R & D & Te
```

- The agent loop and orchestrator run on the **host**. Only tool execution runs in per-instance Docker containers.
- One `SharedBudget` per instance is charged by a single `LLMClient` wrapper across all roles, including embeddings and memory operations.
- The Coordinator is graph logic over typed state, not another LLM.

## Experimental design

Every variant is a config (`configs/variants/*.yaml`) run on the same frozen instance subset, seeds, and budget.

| Axis | Variants |
|---|---|
| Topology | `single`, `single_plus_tools`, `multi3`, `multi5` |
| Memory | none, working, working + episodic |
| Routing | rule-based, LLM-routed |
| Call reduction | context pruning, handoff summaries, caching, early stopping, role skipping |
| Model | strong vs. cheaper model, per role |

`single_plus_tools` gives the control the same tools and index as the multi-agent variants, so tool effects and collaboration effects are measured separately.

**Metrics:** resolve rate, cost per resolved issue, LLM calls per task, tokens, wall time, per-role cost, loop counts, memory hit rate, failure taxonomy. Multiple seeds, paired bootstrap 95% CIs, McNemar's test.

## Validity guarantees

- Agents never see the gold patch, `FAIL_TO_PASS`, `PASS_TO_PASS`, or hints. This is enforced by tests across tasks, memory, index, retrieval, and handoffs.
- Resolve labels come **only** from the official SWE-bench harness.
- Episodic memory is scoped per instance; the index is built from `base_commit` only.
- A disabled component adds zero LLM calls and zero cost.
- Mismatched-budget comparisons are rejected by the experiment runner.
- Failures and timeouts are stored as data; instances are never silently dropped.
- All reported numbers regenerate from stored traces via `make report`.

## Quickstart

Requires Python 3.11+, Docker, and an LLM API key.

```bash
git clone https://github.com/AnthoniaEfe/fob.git && cd {{repo}}
cp .env.example .env                 # add API keys (host only; never mounted in containers)
make setup                           # install deps, start Postgres, Redis, pgvector
make lint typecheck test             # sanity check (no live LLM calls)

# Run the single-agent baseline on a 5-instance pilot
make run-eval CONFIG=configs/experiments/baseline_v1.yaml

# Run the ablation matrix on a pilot
make run-matrix CONFIG=configs/experiments/pilot_matrix.yaml

# Generate metrics, CIs, and tables from the database
make report
```

API (FastAPI, `docker compose up api`, docs at `/docs`): `POST /runs`, `GET /runs/{id}`, `GET /runs/{id}/instances/{iid}`, plus approval endpoints for the interactive checkpoint.

## Repo layout

```
src/sweagent_lab/
  config/ llm/ sandbox/ tools/ agent/ data/ eval/ tracing/ db/ api/ analysis/   # Phase 1
  orchestration/ agents/ memory/ index/ approval/ security/ experiments/        # Phase 2
configs/{experiments,variants}/   prompts/   docs/   tests/
```

## Results

Preliminary results are labeled as such. Final numbers are generated from the database.

| Variant | Resolve rate (95% CI) | $ / resolved | Calls / task |
|---|---|---|---|
| single | {{ }} | {{ }} | {{ }} |
| single_plus_tools | {{ }} | {{ }} | {{ }} |
| multi3 | {{ }} | {{ }} | {{ }} |
| multi5 | {{ }} | {{ }} | {{ }} |

Full analysis and failure taxonomy: [`docs/`](docs/) · Raw traces and configs: {{release link}}

## Roadmap

- [x] **Phase 1:** single-agent baseline, sandbox, tool layer, eval harness
- [ ] **Phase 2:** multi-agent graph, memory, code index, reliability, approval, security
- [ ] **Phase 3:** controlled ablations, failure analysis, paper
- [ ] **Later:** custom orchestrator, cross-instance memory experiments, additional benchmarks

## Docs

[Architecture](docs/architecture.md) · [Security and threat model](docs/security.md) · [Baseline report](docs/baseline_report.md) · [Phase 2 report](docs/phase2_report.md) · [Dev log](docs/devlog.md)

## Limitations

Results are specific to the tested models, the SWE-bench subset, and Python repositories. The subset is small, so effect sizes are reported with CIs rather than as leaderboard claims. Prompts are not tuned per variant beyond what is documented.

## Citation

```bibtex
@misc{ {{key}},
  title  = {{{paper title}}},
  author = {{{your name}}},
  year   = {2026},
  url    = {{{arXiv link}}}
}
```

## License

MIT. SWE-bench is subject to its own license.
