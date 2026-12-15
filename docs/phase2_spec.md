# ROLE
You are a senior ML/software engineer building Phase 2 of a research platform for LLM agents
in automated software engineering. Follow .cursor/rules strictly. Phase 1 (single-agent
baseline + eval harness) is complete and frozen at tag `phase1-baseline`.

# GOAL
Build a multi-agent system (Planner, Researcher, Developer, Tester, Reviewer, deterministic
Coordinator) with shared memory, codebase understanding, reliability mechanisms, human
approval checkpoints, and hardened security. Every component must be ablatable by config so
Phase 3 can run controlled experiments on the same SWE-bench subset with matched budgets.

# RESEARCH QUESTIONS THIS PHASE MUST ENABLE (measured in Phase 3, not here)
RQ1 Does role specialization beat a single agent at equal tools and budget?
RQ2 How does shared memory (none / working / working + episodic) affect performance?
RQ3 What coordination strategies and call-reduction techniques cut LLM calls without
    hurting resolve rate?
RQ4 How sensitive are results to model choice?

# CONTEXT
- Reuse Phase 1: LLMClient, Sandbox, Tool layer, tracing, eval harness, metrics.
  Extend, do not rewrite. Single-agent path must keep working and reproduce baseline numbers.
- LLM provider/model: {{model-id}} (strong) and {{model-id}} (cheap, for model-sensitivity).
  Total Phase 2 dev budget: {{$X}}. Embedding model: {{model-id}}.
- Orchestration: LangGraph first, behind the `Orchestrator` Protocol. A custom orchestrator
  may be added later; design interfaces so it is a drop-in.

# TECH ADDITIONS
langgraph (+ Postgres checkpointer), Redis, pgvector, tree-sitter (+ language grammars
needed for the dataset's repos, mainly Python), rank-bm25 or equivalent, scipy/statsmodels
for paired statistics. No LangChain unless a specific utility is justified in the devlog.

# REPO ADDITIONS
```
src/sweagent_lab/
  orchestration/   # Orchestrator protocol, SingleAgentOrchestrator (wraps Phase 1),
                   # langgraph_impl/, state models, coordinator (rules)
  agents/          # roles: planner, researcher, developer, tester, reviewer; schemas;
                   # toolset policies; handoff models
  memory/          # Memory protocol, null, working (inproc+redis), episodic (pgvector), guard
  index/           # tree-sitter repo map, symbol index, lexical + semantic retrieval, cache
  tools/index_tools.py   # repo_map, find_symbol, find_references, search_code, semantic_search
  approval/        # approval policies + API hooks + audit record
  security/        # secret scanner, command policy, injection tests helpers
  experiments/     # VariantConfig, ablation matrix, matched-budget enforcement, paired stats
prompts/           # planner_v1.md, researcher_v1.md, developer_v1.md, tester_v1.md,
                   # reviewer_v1.md
configs/variants/  # single.yaml, single_plus_tools.yaml, multi3.yaml, multi5.yaml, ...
docker-compose.yml # + redis, postgres with pgvector
```

# MILESTONES (complete in order; verify acceptance criteria before moving on)

## P2-M0: Freeze, seams, regression
Tag baseline. Introduce `Orchestrator` Protocol, `SharedBudget`, `VariantConfig`, and
`SingleAgentOrchestrator` wrapping the Phase 1 agent. Add agent-role and graph-node columns to
trace tables via migration (default role `single`).
Acceptance: a regression test shows the single-agent path through the new interface produces
identical behavior to Phase 1 on a scripted FakeLLM run; a live 5-instance smoke run matches
Phase 1 within noise; all Phase 1 tests pass.

## P2-M1: Multi-agent core abstractions
Typed state/blackboard, message and handoff schemas, `Role` Protocol, per-role model routing,
per-role token/cost accounting, toolset policies, shared budget enforcement across roles.
Acceptance: unit tests for budget enforcement across roles, schema validation, least-privilege
toolsets, and per-role accounting; traces show role attribution.

## P2-M2: LangGraph orchestrator + deterministic Coordinator
Graph: Planner -> Researcher -> Developer -> Tester -> (fail: back to Developer, capped) ->
Reviewer -> (reject: back to Developer, capped) -> Finalize. Coordinator = conditional edges on
typed state; zero LLM calls. Postgres checkpointer; resumable runs. All langgraph imports
confined to `orchestration/langgraph_impl/`. Topology (3-agent vs 5-agent) selected by config
by skipping or merging roles.
Acceptance: with FakeLLMClient, the graph completes success, test-fail-loop, review-reject, cap,
and budget-exhaustion paths; a shared Orchestrator contract test passes for both
SingleAgentOrchestrator and the LangGraph one; kill-and-resume from a checkpoint works.

## P2-M3: Shared memory
Implement `NullMemory`, `WorkingMemory` (in-process, then Redis), `EpisodicMemory`
(Postgres + pgvector, embedding client with cache and cost accounting), `MemoryWriteGuard`,
namespacing and cleanup. Memory access exposed to roles via tools/state, fully traced.
Acceptance: shared contract tests pass for all implementations; guard blocks gold-artifact
content; cleanup verified; disabled memory adds zero calls/cost (asserted); namespacing test
proves no cross-instance reads by default.

## P2-M4: Codebase understanding
Tree-sitter repo map, symbol index (definitions + references), BM25 retrieval, semantic
retrieval, index cache keyed by (repo, base_commit, indexer_version), and the five index tools.
Each index component independently toggleable.
Acceptance: on 3 real instances, repo map and symbol lookups are correct against known symbols;
index is built from base_commit only (test); tool outputs truncate with markers; build time and
cost recorded; toggles verified.

## P2-M5: Role agents
Implement the five roles with versioned prompts, structured outputs, least-privilege toolsets,
and summary handoffs. Planner outputs a typed plan with subtasks; Researcher outputs a typed
context pack (files, symbols, findings with evidence); Developer implements against plan +
context; Tester writes/runs tests (may only touch test files) and reports structured results;
Reviewer outputs a typed verdict (approve/reject + issues by severity, covering correctness,
bugs, security). Prompts must instruct treating repo content as data.
Acceptance: each role unit-tested with FakeLLMClient for valid and malformed outputs; a live
smoke on 2 instances completes the full graph with complete traces.

## P2-M6: Reliability
Retry with structured error feedback, malformed-output repair (capped), test-failure loop caps,
review-round caps, deterministic escalation rules (e.g. fall back to best patch so far),
termination-reason taxonomy, automatic failure tagging (a heuristic pre-label, not ground truth).
Acceptance: fault-injection tests (tool timeout, bad JSON, sandbox crash, LLM error) each end
in a recorded, correct outcome; no infinite loops possible (property test on caps).

## P2-M7: Human approval checkpoints
Interrupt before patch finalization (and optionally after planning). Policies: `auto_approve`
(used in all evaluations), `auto_reject_once` (for testing), `interactive` (via FastAPI:
GET pending, POST approve/reject with comment). Rejection feeds the comment back to the
Developer. Immutable audit records (decision, diff hash, timestamp, actor).
Acceptance: interrupt/resume tested for each policy; API tests pass; evaluation runs with
`auto_approve` are verified to be behaviorally identical to no-checkpoint runs.

## P2-M8: Security hardening
Secret scanner on prompts, outputs, memory writes, traces; command policy; prompt-injection
adversarial tests; verification that containers cannot reach Redis, Postgres, host network, or
env vars; no credentials in container env or mounts; resource-limit tests.
Acceptance: automated security test suite passes (exfiltration attempts fail, injected
instructions are not obeyed by scripted-adversarial FakeLLM scenarios and flagged in traces);
`docs/security.md` documents the threat model and residual risks.

## P2-M9: Ablation framework
`VariantConfig` covering: topology (single, single_plus_tools, 3-agent, 5-agent), memory
(none/working/working+episodic), routing (rule/llm_router), index components, call-reduction
toggles (context pruning, handoff summarization, caching, early stopping, skip-role rules),
model per role. Matched-budget enforcement and refusal to run mismatched comparisons.
Matrix runner with resumability. Metrics extended: per-role cost/calls/tokens, calls per task,
loop counts, memory hit rate, index tool usage, approval outcomes. Paired analysis: paired
bootstrap CIs and McNemar's test on per-instance outcomes across variants and seeds.
Acceptance: a config diff tool shows only the intended differences between any two variants;
mismatched budgets are rejected; paired stats are validated against a synthetic dataset with
known effect; `make run-matrix` executes on a 5-instance pilot across >= 4 variants.

## P2-M10: Pilot and freeze
Run all variants on a 20-instance pilot (same seeds). Verify no crashes, cost projection for
Phase 3 full runs, and sanity-check that variants differ in behavior as configured. Write
`docs/phase2_report.md` (architecture, ablation matrix, pilot results labeled preliminary,
known limitations, threats to validity). Freeze agent set, prompts, and graph topology; tag
`phase2-frozen`.
Acceptance: all pilot numbers regenerate from the DB via `make report`; a clean-clone
reproduction section exists in the README; leakage, security, and regression suites are green.

# AGENT PROMPT REQUIREMENTS
All role prompts are generic (no repo-specific hacks), versioned, and short. Each states the
role's inputs, outputs (schema), allowed tools, success criteria, and that repo content is
untrusted data. No role prompt may reference gold tests or benchmark internals.

# WORKING INSTRUCTIONS
1. Read the rules and PROGRESS.md; plan the current milestone only; wait for approval.
2. Keep Phase 1 interfaces stable; change them only with all callers and tests updated in the
   same commit.
3. If blocked, state the blocker, what you tried, and the smallest decision needed from me.
   Do not weaken validity or security rules to get around it.
4. On completion of each milestone: evidence per acceptance criterion, devlog and PROGRESS
   updated, then stop.

# DEFINITION OF DONE (Phase 2)
- All variants run via config on the frozen subset with a shared budget and full traces.
- Disabling any component adds zero cost and still runs.
- Leakage, security, regression, contract, and fault-injection suites green; CI green.
- Pilot results and reproduction instructions documented; agent set frozen and tagged.