# Bounded Investigator Local LLM Reliability Baseline

Reproducible benchmark for `qwen3:4b-q4_K_M` (and `qwen3:8b` if installed) on Ollama using `contracts/models.py` (`InvestigatorOutput`, `EvidenceItem`, `validate_evidence_citations`) and `dev`-split scenarios from `eval/split.py`.

## Prerequisites
- Python environment synced via `uv sync` (with `httpx` installed in `.venv`)
- Ollama running locally at `http://localhost:11434` (`ollama serve`) with `qwen3:4b-q4_K_M` pulled

## One-Command Rerun
From the repository root (`e:\AI-SRE`):

```powershell
# 1. Generate the 20 dev-split synthetic cases
.\.venv\Scripts\python.exe docs/spikes/2026-12-23/B/evidence/generate_cases.py

# 2. Run Mode 1 (single-shot) and Mode 2 (tool-loop) across 4B configs
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\python.exe -u docs/spikes/2026-12-23/B/evidence/run_benchmark.py --configs 4b_nothink_free 4b_nothink_schema 4b_think_free 4b_think_schema --modes mode1 --repeats 3 --max-cases 20
.\.venv\Scripts\python.exe -u docs/spikes/2026-12-23/B/evidence/run_benchmark.py --configs 4b_nothink_free 4b_nothink_schema --modes mode2 --repeats 3 --max-cases 20
.\.venv\Scripts\python.exe -u docs/spikes/2026-12-23/B/evidence/run_benchmark.py --configs 4b_think_free 4b_think_schema --modes mode2 --repeats 2 --max-cases 10

# 3. Compute Wilson 95% CIs, category breakdowns, and failure modes
.\.venv\Scripts\python.exe docs/spikes/2026-12-23/B/evidence/analyze_results.py
```

## Outputs
- `docs/spikes/2026-12-23/B/evidence/cases/*.json` — 20 dev-split synthetic cases
- `docs/spikes/2026-12-23/B/evidence/raw/<config>_<mode>/<case>-r<repeat>.json` — raw Ollama responses
- `docs/spikes/2026-12-23/B/evidence/results.csv` — per-call metrics
- `docs/spikes/2026-12-23/B/evidence/analysis.json` — aggregated rates, Wilson 95% CIs, and failure modes
