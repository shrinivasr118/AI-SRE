# Decision Log

Format: one ADR per decision. Changes to a frozen decision need a new ADR that supersedes the old one, with a reason.

## ADR-0001: Scope, plan and claims (2026-12-01) - FROZEN

### Project
Bounded AI SRE Agent: Change-Aware Root Cause, Blast-Radius Reports and Verified Rollback.
Goal: a portfolio project for internships and placements at product, platform and observability companies. A paper is not the goal; a workshop note is optional.

### Architecture (frozen)
1. Deterministic watcher (no LLM): detects SLO breaches (p95 latency, 5xx burn rate), nominates the failing hop via trace critical-path analysis.
2. Bounded investigator agent (LLM, read-only tools): allow-listed PromQL, trace summaries, scoped logs, dependency graph, service/window-scoped git log and diff, deploy events. Output is schema-checked JSON with evidence IDs. An evidence gate rejects any citation that does not exist.
3. Change analyst: deterministic commit ranker fused with LLM diff reading. Ranks commits and config/flag changes.
4. Policy engine: Tier 0 observe; Tier 1 automatic (restart, bounded scale-up, flag back to last-known-good, circuit breaker) with rate limits, dry-run and inverse actions; Tier 2 human-approved git revert.
5. Rollback executor (never an LLM): pre-flight checks, revert on a branch, blue-green swap, 30-60 s verification against the pre-incident baseline, automatic undo if worse, append-only audit log.
6. Damage Report: deterministic blast radius, trace waterfall, metric deltas, action log. LLM narrative must cite evidence IDs.

### Arms compared
A0 deterministic only. A1 single ReAct agent. A2 role-separated multi-agent. A3 simple free-access harness.

### Targets
ShopLab (own system, 8-10 FastAPI services, Postgres, Redis, real git history, scripted regressions). OpenTelemetry Astronomy Shop with flagd flags kept in git. One public benchmark (SREGym or AIOpsLab on kind) after a feasibility spike.

### Plan (10 weeks, must-haves first)
| Week | Deliverable |
|------|-------------|
| 0-1  | Repo, contracts, ShopLab skeleton with OTel/Prometheus/Jaeger, deployer + deploy events, benchmark spike (go/no-go) |
| 2    | Fault injectors, scenarios 1-12 runnable, watcher |
| 3    | Investigator tools, evidence gate, LLM layer (timeouts, retries, schema validation, fallback), record/replay |
| 4    | Change analyst (ranker + diff reading) |
| 5    | Policy engine, rollback executor, audit log |
| 6    | Damage Report, guardrails, abstain/escalate and calibration |
| 7    | All scenarios runnable; A0-A3 on dev split |
| 8    | Chosen public benchmark adapter, RCAEval comparison (if not cut) |
| 9    | Test split run ONCE; writeup |
| 10   | Hardening, threat model, runbook, demo, buffer |

### Cut order if late (first cut first)
1. Scale test  2. RCAEval comparison  3. Multi-agent arm (A2)  4. OTel Astronomy Shop  5. Tier 1 breadth

Never cut: evidence gate, verified rollback with auto-undo, audit log, guardrails, record/replay tests, dev/test discipline.

### Evidence rules (frozen)
- About 24 scenarios in `docs/scenarios.yaml`. The dev/test split is computed by `eval/split.py` from that file, never chosen by hand.
- The test split is run once, at the end. `results/test_run.lock` is committed after that run and blocks reruns.
- 5 runs per scenario. Report n, confidence intervals, model, cost.
- Compare with published numbers only on the same problems.
- Never tune on the test split.

### Allowed and forbidden claims
Allowed: "Built to production practices and tested under fault injection, not deployed in production."
Forbidden: "production-ready", any number not produced by our own runs, any novelty claim beyond the three below.

### Claimed contributions (small, and only these)
1. Culprit-commit attribution slice with scrubbed commit messages and a deterministic baseline.
2. Commit-level verified-rollback protocol.
3. Honest architecture ablation, plus external validity on an app we did not write.

### Open decisions (must be closed by end of week 1)
- LLM API provider and monthly cost cap.
- First public benchmark (default SREGym; spike decides).
- Final ShopLab service count (6 vs 8, depends on team RAM).

## ADR-0002: Close week-1 open decisions (2026-12-03)

### LLM provider and cost cap
- Provider/model: Local inference via Ollama (specific model selected in Week 3 after structured-output checks).
- Monthly cost cap: `$0` USD (local-only inference, zero paid API spend).
- Enforcement: a hard cap (`LLM_MONTHLY_COST_CAP_USD=0`) in the LLM client wrapper that refuses paid external API calls, paired with record/replay mode for deterministic tests.
- Reason: zero API cost across 24 scenarios x 5 runs x arms (A1-A3), no external rate limits, and full reproducibility.

### First public benchmark
- Default: SREGym (per ADR-0001). Final go/no-go after the feasibility spike (Day 1/2 time-boxed spike).
- Fallback: AIOpsLab on kind.

### ShopLab service count
- Decision: `6` services, based on measured host RAM (~15.3 GiB) and Docker WSL2 Engine memory (`11,483,639,808` bytes / ~10.7 GiB across 16 CPUs) in Step 1.
- Reason: running 6 FastAPI services plus Postgres, Redis, OTel Collector, Prometheus, Jaeger, and local Ollama inference fits safely within ~10.7 GiB Docker memory without swapping or OOM kills.

### ShopLab repository layout
- ShopLab lives in its **own git repository/directory** (`shoplab/`), separate from this agent repo.
- Reason: the agent's git log/diff tools and verified rollback must operate on the *target system's* history, not on the agent's own source.


