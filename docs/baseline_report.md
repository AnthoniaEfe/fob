# Baseline report: baseline_v1

All numeric results in this file are **regenerated from stored traces**
via `make report` (`recorder=jsonl`). Do not hand-edit numbers.

- config: `configs/experiments/baseline_v1.yaml`
- seeds: 3
- instance-trials (pooled): 15
- resolved (pooled): 0
- resolve_rate (pooled): 0.0000 (95% CI [0.0000, 0.0000]; bootstrap n=10000, seed=0)
- mean cost/instance USD: 0.000200
- mean cost/resolved USD: n/a
- mean LLM calls: 2.00
- mean wall seconds: 0.06

## Per-seed results

| seed | run_id | n | resolved | resolve_rate | cost/inst | mean calls | mean wall_s |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | `07761e73-dec6-4336-bc9d-2512a0f66792` | 5 | 0 | 0.0000 | 0.000200 | 2.00 | 0.04 |
| 1 | `69786f3f-c6eb-4876-a960-49d709232f24` | 5 | 0 | 0.0000 | 0.000200 | 2.00 | 0.04 |
| 2 | `3ab0b7ca-2a74-49dd-a1e1-867ecf7be743` | 5 | 0 | 0.0000 | 0.000200 | 2.00 | 0.09 |

## Cost breakdown (pooled)

- total instance-trials: 15
- mean cost per instance: $0.000200
- mean cost per resolved: n/a (zero resolves)

## Termination reasons (pooled)

- submit: 15

## Comparison to published numbers (sanity check)

The figures below are **external references**, not outputs of this platform.
They are included only as a rough sanity check for model class / dataset.
Do not treat them as a controlled comparison: tools, budgets, prompts,
harness versions, and subset freezes differ.

| System | Model class | Dataset | Reported resolve rate | Source | Notes |
| --- | --- | --- | --- | --- | --- |
| SWE-agent | GPT-4 Turbo class | SWE-bench Lite | ~18% (early reports; check paper for exact split) | Yang et al., SWE-agent (arXiv:2405.15793) | Agent scaffolding differs; not a like-for-like control. |
| Agentless | GPT-4o class | SWE-bench Lite | see paper table for exact % | Xia et al., Agentless (arXiv:2407.01489) | Localization+repair pipeline; different tools/budget. |
| OpenHands / CodeAct-style agents | various proprietary + open weights | SWE-bench Verified / Lite | see current public leaderboard | SWE-bench leaderboard (https://www.swebench.com/) | Leaderboard numbers move; cite snapshot date if comparing. |

**Caveats for this repo's offline pilot:** FakeLLM + UnlabeledHarness
leave resolve labels unset (`resolved=None`); they are not SWE-bench
resolve rates. Live runs (`MODE=live` + official harness) are required
before any comparison to the table above.

## Failure export

Unresolved / unlabeled instances: `outputs/baseline_v1/failures.csv`
(columns `category`, `root_cause`, `notes` left blank for manual taxonomy).

## Regenerated run ids

- seed=0 run_id=`07761e73-dec6-4336-bc9d-2512a0f66792` config_hash=`sha256:c27eb0049d6154d0be08162880151e3559c99a083d75017584b3b526371709e2`
- seed=1 run_id=`69786f3f-c6eb-4876-a960-49d709232f24` config_hash=`sha256:fce38d4150b65caff14ecaa841f81fd464970bc4093d86b2dcd3e1ee85a4a807`
- seed=2 run_id=`3ab0b7ca-2a74-49dd-a1e1-867ecf7be743` config_hash=`sha256:8bdba38a5cb09713b4723551dbe39add615fd0b2419d9e4f06328506e9c0cb12`
