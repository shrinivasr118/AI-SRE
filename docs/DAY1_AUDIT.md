# Day 1 Audit of Existing Repository Skeleton

- **Date:** 2026-12-03
- **Audited commit:** `b5d7e08` (`action-json is updated`)
- **Host / Docker baseline (Step 1):** WSL2 `Ubuntu-24.04` on Windows 11 (~15.3 GiB host RAM); Docker Engine reports `CPUs: 16`, `Memory: 11483639808` (~10.7 GiB). Toolchain verified: `git 2.43.0`, `docker 29.6.1`, `docker compose v5.3.0`, `Python 3.12.3`, `GNU Make 4.3`, `uv 0.13.12`.

## Existing Files and Folders

| Path | What it contains | Missing relative to ADR-0001 / Day 1 | What we will extend today |
|---|---|---|---|
| `.gitignore` | Basic Python ignores (`.venv/`, `venv/`, `__pycache__/`, `*.py[cod]`, `.pytest_cache/`, `.coverage`, `*.egg-info/`, `dist/`, `build/`) | Secret/env ignores (`.env`, `.env.*`, `!.env.example`, `*.pem`, `*.key`), `.mypy_cache/`, `.ruff_cache/`, `results/raw/`, `shoplab-data/` | Append missing ignore patterns without removing existing ones |
| `LICENSE` | MIT License (2026 Shrinivas R) | Nothing | Leave untouched |
| `Makefile` | `test` (`pytest -q`) and `eval-test` (checks/creates `results/test_run.lock`) | `setup`, `lint`, `fmt`, `type`, `check`, `up`, `down`; `uv run` invocation | Merge new targets while preserving `eval-test` intact |
| `README.md` | 2-line project summary | Architecture/setup pointers (optional later) | Leave as-is for Day 1 |
| `contracts/action.schema.json` | JSON Schema (Draft 2020-12) for `Action` with tier 0/1/2, `dry_run`, conditional `inverse_action`, `approved_by`, `evidence_ids` | Pydantic models + exported JSON Schemas, tests | Add Pydantic `PolicyAction`/`Action` aligned with this schema + tests |
| `contracts/deploy_events.schema.json` | JSON Schema for `DeployEvent` (`event_id`, `service`, `kind`, `commit_sha`, `previous_sha`, `image`, `timestamp`, `actor`) | Pydantic model + tests | Add Pydantic `DeployEvent` aligned with this schema + tests |
| `contracts/evidence.schema.json` | JSON Schema for `Evidence` (`evidence_id`, `incident_id`, `kind`, `source`, `retrieved_at`, `content_sha256`, `summary`, `untrusted`) | Pydantic model + tests | Add Pydantic `EvidenceItem` aligned with this schema + tests |
| `contracts/incident.chema.json` | JSON Schema for `Incident` (`incident_id`, `detected_at`, `slo`, `observed`, `threshold`, `nominated_hop`, `window`); note filename typo (`chema` instead of `schema`) | Pydantic model + tests; clean `incident.schema.json` filename | Keep compatibility / add `incident.schema.json` + Pydantic `SLOBreach`/`Incident` model + tests |
| `contracts/` (missing schemas) | N/A | `InvestigatorOutput` (hypotheses + evidence gate), `AuditRecord` (hash-chained append-only log), `Scenario` | Add Pydantic models, exported JSON Schemas, evidence-gate validator, and `tests/test_contracts.py` |
| `docs/DECISION.md` | Frozen `ADR-0001` (2026-12-01) defining scope, architecture, arms A0-A3, targets, 10-week plan, cut order, evidence rules, claims, and 3 open week-1 decisions | `ADR-0002` closing LLM provider/cost cap, benchmark default, ShopLab service count, and ShopLab separate repo layout | Append `ADR-0002` without modifying `ADR-0001` |
| `docs/scenarios.yaml` | Already populated and frozen (`# Frozen on 2026-12-01`) with all 24 scenarios (`code-01..07`, `cfg-01..03`, `infra-01..05`, `decoy-01..04`, `multi-01..05`) | Nothing structural (already beyond Day 1 placeholder skeleton) | Preserve frozen IDs/categories untouched; validate against `Scenario` contract |
| `eval/split.py` | Deterministic stratified split `assign(scenarios, seed="aisre-v1", test_frac=0.4)` using SHA-256 per category | CLI entrypoint / loader reading `docs/scenarios.yaml` | Keep `assign()` intact; add YAML loader / CLI entrypoint |
| `tests/test_split.py` | 3 unit tests for determinism, per-category coverage, and seed sensitivity on a synthetic dict | Tests exercising `docs/scenarios.yaml` loading, disjointness, and stability | Extend `tests/test_split.py` while keeping existing tests green |

## Missing Top-Level Scaffolding Relative to ADR-0001

- Python tooling & config: `pyproject.toml`, `.pre-commit-config.yaml`, `.env.example`
- Component directories: `infra/`, `watcher/`, `investigator/`, `change_analyst/`, `policy/`, `executor/`, `report/`, `results/`
- Target system repo: `shoplab/` (separate git repo per ADR-0002, starting with a tiny OTel-instrumented FastAPI hello service for Step 9 verification)
- CI workflow: `.github/workflows/ci.yml`
