# ROLE
You are a senior ML/software engineer building the Phase 1 foundation of a research platform
for studying LLM agents on automated software engineering. Follow AGENTS.md strictly.

# GOAL
Deliver a single-agent baseline and a reproducible evaluation harness that runs on a
{{50-100}}-instance subset of {{SWE-bench Lite | SWE-bench Verified}}, records full
traces and costs in PostgreSQL, and reports resolve rate, cost, tokens, LLM calls, and
wall time with confidence intervals. This baseline is the control for later multi-agent
experiments, so correctness, reproducibility, and extensibility matter more than features.

# CONTEXT
- Research question for later phases: does role specialization + shared memory improve
  resolve rate per dollar over a single agent with the same tools and budget?
- Therefore the baseline must be a strong, fair, well-instrumented single agent, and the
  tool layer and LLM layer must be reusable verbatim by Phase 2 agents.
- LLM provider: {{OpenAI | Gemini | Anthropic}}, model {{model-id}}. Budget: {{$X}} total.
- Dev environment: {{OS, Docker available?, GPU none}}.

# TECH STACK
Python 3.11+, uv or poetry (lockfile), Pydantic v2, FastAPI, SQLAlchemy 2 + Alembic,
PostgreSQL, Docker SDK for Python, pytest, ruff, mypy, GitHub Actions, official `swebench`
package for evaluation. Do not use LangChain or LangGraph in Phase 1.

# REPO LAYOUT
```
src/sweagent_lab/
  config/        # pydantic config models, loader, config hashing
  llm/           # LLMClient protocol, provider impls, cache, cost table, FakeLLMClient
  sandbox/       # Sandbox protocol, DockerSandbox, image build/pull for SWE-bench instances
  tools/         # Tool protocol + registry: read_file, edit_file (str_replace), create_file,
                 # list_dir, grep/search, run_command (timeout), run_tests, git_diff, submit
  agent/         # Agent protocol, ReActAgent, prompts (versioned), loop, budget guards
  data/          # SWE-bench loader, instance models, leakage-safe view for the agent
  eval/          # runner (parallel), patch export, official-harness invocation, metrics
  tracing/       # TraceRecorder protocol, Postgres recorder, JSONL fallback recorder
  db/            # SQLAlchemy models, migrations
  api/           # FastAPI app
  analysis/      # scripts: aggregate metrics, bootstrap CIs, failure-taxonomy export
configs/experiments/   # versioned YAML per experiment
docs/ (proposal/, devlog.md, architecture.md)
tests/
docker-compose.yml     # postgres + api
Makefile               # make setup, lint, test, run-eval, report
```

# MILESTONES (complete in order; verify acceptance criteria before moving on)

## M0: Scaffolding
Repo, tooling, lockfile, CI, Makefile, docker-compose (Postgres), config system with
config hashing, devlog, architecture doc stub.
Acceptance: `make setup && make lint && make test` pass on a clean clone; CI green.

## M1: Data layer + leakage guard
Load SWE-bench instances; define `Instance` (full) and `AgentTask` (agent-visible view:
repo, base_commit, problem_statement only). Subset selection is deterministic from a seed
and saved as a frozen instance-ID list in the config.
Acceptance: a unit test proves `AgentTask` contains no gold patch, tests, or hints.

## M2: Sandbox
`DockerSandbox` implementing: start(instance), exec(cmd, timeout), read/write files,
get_diff(), stop(). One container per instance with the repo at base_commit and the
environment installed (reuse SWE-bench instance images where possible). Resource limits,
no network, guaranteed cleanup (context manager + crash-safe).
Acceptance: integration test runs a command, edits a file, retrieves a git diff, and
confirms cleanup, on 2 real instances.

## M3: Tool layer
Implement all tools per the Tool protocol with JSON-schema definitions for LLM
function-calling, output truncation, timeouts, and structured results. `edit_file` must
fail with an informative error on ambiguous or missing matches. `run_tests` must not
leak gold tests (the agent runs only tests it finds or writes itself).
Acceptance: unit tests for each tool incl. error paths; tools work inside the sandbox.

## M4: LLM layer
`LLMClient` with provider impl, retries/backoff, timeouts, token + cost accounting
(cost table in config), disk cache, tool-calling support, and `FakeLLMClient` for tests.
Acceptance: tests cover retry, cache hit/miss, cost math, and fake-client scripting.

## M5: Single-agent baseline
`ReActAgent`: system prompt (versioned file), loop of think -> tool call -> observation,
context management (truncate old observations with markers, never silently drop the
task), budget guards (steps, cost, wall time), clean `submit` termination, and final
patch extraction via `git diff` in the sandbox. Handle malformed tool calls with
corrective feedback and a retry cap.
Acceptance: end-to-end test with `FakeLLMClient` completes and produces a patch; live
smoke test on 2 instances produces patches and complete traces within budget.

## M6: Tracing + storage
Postgres schema: runs, run_instances, steps, llm_calls, tool_calls, eval_results.
Record every message, tool call, token count, cost, latency, and termination reason.
JSONL fallback recorder. Alembic migrations.
Acceptance: a run is fully reconstructable from the DB; a query script reproduces
per-run cost and call totals that match the logged values.

## M7: Evaluation harness
Runner: executes N instances with configurable parallelism, per-instance isolation,
resumability (skip completed instance IDs), and failure capture. Exports predictions in
SWE-bench format and invokes the official harness. Stores resolved/unresolved +
harness logs. Metrics script: resolve rate, cost per instance, cost per resolved
instance, mean/median calls, tokens, wall time, termination-reason breakdown, and
bootstrap 95% CIs. Supports multiple seeded runs per config.
Acceptance: `make run-eval CONFIG=configs/experiments/baseline_v1.yaml` runs end-to-end
on a 5-instance pilot and outputs a metrics report (JSON + markdown).

## M8: FastAPI service
Endpoints: POST /runs (submit config), GET /runs/{id} (status, aggregate metrics),
GET /runs/{id}/instances/{iid} (trace), GET /runs (list). Background execution via a
simple worker (no Celery). Pydantic request/response models, OpenAPI docs.
Acceptance: API tests pass; a run can be submitted and inspected via HTTP.

## M9: Baseline experiment + report
Run the full baseline on the frozen subset, {{3}} seeded runs. Produce:
`docs/baseline_report.md` with results table, CIs, cost breakdown, termination reasons,
a comparison against published numbers for the same model class (sanity check, with
caveats), and a failure export (CSV of 30-50 unresolved instances with fields
for manual categorization: category, root cause, notes).
Acceptance: all numbers regenerate from the DB via `make report`; README has a
one-command reproduction section.

# AGENT PROMPT REQUIREMENTS (for the ReActAgent system prompt)
Instruct the agent to: explore before editing (locate relevant files via search), reproduce
the issue when feasible, make minimal targeted changes, run relevant existing tests,
avoid editing test files unless needed, and call `submit` when done. Keep the prompt
generic (no repo-specific hacks). Version it as `prompts/react_v1.md`.

# WORKING INSTRUCTIONS
1. Start by reading AGENTS.md, then output a brief plan for M0 only. Proceed milestone by
   milestone; after each, print the acceptance-criteria evidence and update docs/devlog.md.
2. Keep public interfaces stable once published; if you must change one, update all
   callers and tests in the same commit.
3. If blocked (missing credentials, Docker issues, harness incompatibility), state the
   blocker, what you tried, and the smallest decision needed from me. Do not work around
   it by weakening validity rules.
4. When complete, output: summary of deliverables, how to reproduce, known limitations,
   and a list of seams where Phase 2 will plug in.

# DEFINITION OF DONE (Phase 1)
- Clean-clone reproduction works in one documented command sequence.
- CI green; mypy strict and ruff clean; unit + integration tests passing.
- Baseline results on the frozen subset with CIs, costs, and call counts stored in
  Postgres and regenerable.
- Leakage test passes; official harness is the sole source of resolve labels.
- Devlog and architecture doc are current.