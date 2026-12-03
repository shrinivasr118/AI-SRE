# Day 1 Log (2026-12-03)

## Completed
- **Step 1 (Toolchain & WSL2):** Set up WSL2 `Ubuntu-24.04` with `~/projects/AI-SRE`; verified `git 2.43.0`, `docker 29.6.1`, `docker compose v5.3.0`, `Python 3.12.3`, `GNU Make 4.3`, and `uv 0.13.12`. Docker Engine reports `16` CPUs and `11,483,639,808` bytes (~10.7 GiB) memory.
- **Step 2 (Repo Audit):** Audited existing skeleton at `b5d7e08` and wrote [docs/DAY1_AUDIT.md](./DAY1_AUDIT.md).
- **Step 3 (Python Tooling):** Added `pyproject.toml`, `uv.lock`, `.pre-commit-config.yaml`, and merged `setup`, `lint`, `fmt`, `type`, `test`, `check`, `up`, `down` into `Makefile` while preserving `eval-test`. `make check` passes cleanly.
- **Step 4 (Secrets Hygiene):** Updated `.gitignore`, added `.env.example` (empty values), created local gitignored `.env` for Ollama (`LLM_MONTHLY_COST_CAP_USD=0`), and configured `gitleaks` (`v8.30.1`) in pre-commit.
- **Step 5 (ADR-0002):** Appended `ADR-0002` to `docs/DECISION.md` without modifying frozen `ADR-0001`: local Ollama (`$0` USD monthly cap), SREGym default benchmark (fallback AIOpsLab), `6` ShopLab services, and separate `shoplab/` git repository.
- **Step 6 (Repo Layout):** Scaffolded `infra/`, `watcher/`, `investigator/`, `change_analyst/`, `policy/`, `executor/`, `report/`, `results/`, and initialized `shoplab/` as a separate git repo (ignored by parent `.gitignore`).
- **Step 7 (Contracts):** Implemented Pydantic v2 models (`EvidenceItem`, `InvestigatorOutput`, `DeployEvent`, `Incident`/`SLOBreach`, `PolicyAction`/`Action`, `AuditRecord`, `Scenario`), exported missing JSON schemas, added `validate_evidence_citations` evidence gate helper, and verified 7 contract test suites in `tests/test_contracts.py` (including cross-validation against JSON Schemas and all 24 scenarios in `docs/scenarios.yaml`).
- **Step 8 (Deterministic Split):** Preserved frozen `docs/scenarios.yaml` and `eval/split.py:assign()`, added YAML loader/CLI entrypoint, and expanded `tests/test_split.py` (5 tests covering determinism, per-category coverage, seed sensitivity, disjointness over all 24 scenarios, and stability when adding a new category).
- **Step 9 (Observability Stack):** Created pinned `infra/compose.observability.yml` (`otel-collector-contrib:0.104.0`, `jaegertracing/all-in-one:1.58`, `prom/prometheus:v2.53.0`) and verified end-to-end trace (`shoplab-hello` in Jaeger) and metric (`shoplab_request_latency_ms_milliseconds_count` in Prometheus) from `shoplab/hello/app.py`.
- **Step 13 (CI):** Added `.github/workflows/ci.yml` running `make check` and `gitleaks/gitleaks-action@v2.3.9` on push/PR.

## Slipped to Day 2
- **Step 10:** Grow `shoplab/` from the hello service to `gateway` + `orders` + Postgres + Redis.
- **Step 11:** Deployer stub emitting `DeployEvent` records.
- **Step 12:** Time-boxed 2-3h SREGym feasibility spike on `kind`.
- **Step 14:** Optional Day-1 `investigator/llm_client.py` stub (needed by Week 3).

## What We Learned
- The repository already had frozen `docs/scenarios.yaml` (all 24 scenarios), `eval/split.py`, and 4 JSON Schemas (`action`, `deploy_events`, `evidence`, `incident.chema.json`), so extending rather than overwriting avoided duplicating or breaking the frozen split.
- Cross-validating Pydantic models against `contracts/action.schema.json` caught that optional `target` properties (`commit_sha`, `flag`, `replicas`) disallow `null`, so serialization for schema checks must use `exclude_none=True`.
- `shoplab/` being its own git repository keeps target-system commit history isolated from the agent repository when ignored via `.gitignore`.

## Day 2 Starting Point
1. Add `gateway` and `orders` services plus Postgres and Redis in `shoplab/compose.yml` exporting OTel traces and metrics.
2. Implement `shoplab/deployer/deploy.py` stub emitting `DeployEvent` records.
3. Run the 2-3 hour time-boxed SREGym feasibility spike and document go/no-go in `docs/spike_benchmark.md`.
