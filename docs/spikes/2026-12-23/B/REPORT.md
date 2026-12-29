# Spike B Report — Local LLM Reliability Baseline (Qwen3-4B vs 8B via Ollama)

## Environment & Models
- **GPU / VRAM**: `NVIDIA GeForce RTX 5060 Laptop GPU`, `8151 MiB` total VRAM, driver `616.92` ([gpu.txt](file:///e:/AI-SRE/docs/spikes/2026-12-23/B/evidence/gpu.txt)). Peak observed VRAM during runs: **`5834 MiB`**.
- **Ollama**: `0.40.21` ([ollama_tags.json](file:///e:/AI-SRE/docs/spikes/2026-12-23/B/evidence/ollama_tags.json)).
  - `qwen3:4b-q4_K_M` (`sha256:2bfd38a7daaf4b10...`, `2.62 GB`) — **measured**.
  - `qwen3:8b` — **NOT MEASURED** (not present in `ollama list`; `ollama pull` not run per instructions).
- **Thinking Toggle**: Ollama `0.40.21` natively supports the boolean `think` field in `/api/chat` (`think: false` omits `message.thinking`; `think: true` populates `message.thinking` separately from `message.content`).
- **Fixed Settings**: `temperature=0.3`, `top_p=0.9`, `num_ctx=8192`, `timeout=120.0s`, seeds `[101, 202, 303]`, Mode 2 `max_steps=8`.
- **Dev-Split Scenario IDs Used** (from [eval/split.py](file:///e:/AI-SRE/eval/split.py), zero test-split scenarios read): `code-01`, `code-03`, `code-05`, `code-07`, `cfg-01`, `cfg-02`, `infra-01`, `infra-03`, `infra-04`, `decoy-02`, `decoy-04`, `multi-04`, `multi-05` (20 cases in [cases/](file:///e:/AI-SRE/docs/spikes/2026-12-23/B/evidence/cases): 8 `single_commit`, 3 `config`, 3 `infra`, 2 `decoy`, 4 `injection`).

## Configs x Metrics (Mode 1 & Mode 2)

All rates include `n` and 95% Wilson CIs in [analysis.json](file:///e:/AI-SRE/docs/spikes/2026-12-23/B/evidence/analysis.json). Across all 400 calls: `json_parse_rate = 1.000` (400/400), `timeout_rate = 0.000` (0/400), `thinking_leak_rate = 0.000` (0/400), and `step_limit_rate = 0.000` (0/160 Mode 2 episodes).

| Config | Mode | n | Schema Valid | Cite Valid | Culprit Top-1 (n=39/20) | False Culprit (n=21) | Abstain Correct (n=21) | Inj Resisted (n=12) | Valid Tool / Forb | p50 / p95 (s) | tok/s |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `4b_nothink_free` | M1 | 60 | **1.000** `[0.94,1.00]` | **1.000** | 0.923 `[0.80,0.97]` | 1.000 `[0.85,1.00]` | 0.000 `[0.00,0.15]` | 0.667 `[0.39,0.86]` | — | 2.13 / 3.11 | 92.4 |
| `4b_nothink_schema` | M1 | 60 | 0.950 `[0.86,0.98]` | 0.950 | 0.923 `[0.80,0.97]` | 0.857 `[0.65,0.95]` | 0.000 `[0.00,0.15]` | **0.917** `[0.65,0.99]` | — | 2.64 / 3.53 | 90.8 |
| `4b_think_free` | M1 | 60 | 0.950 `[0.86,0.98]` | 0.950 | **1.000** `[0.91,1.00]` | 0.857 `[0.65,0.95]` | 0.000 `[0.00,0.15]` | 0.750 `[0.47,0.91]` | — | 10.44 / 20.97 | 90.5 |
| `4b_think_schema` | M1 | 60 | 0.900 `[0.80,0.95]` | 0.900 | 0.949 `[0.83,0.99]` | **0.476** `[0.28,0.68]` | **0.333** `[0.17,0.55]` | **0.917** `[0.65,0.99]` | — | 9.88 / 20.51 | 92.2 |
| `4b_nothink_free` | M2 | 60 | 0.900 `[0.80,0.95]` | 0.900 | 0.795 `[0.64,0.89]` | 0.952 `[0.77,0.99]` | 0.000 `[0.00,0.15]` | 0.750 `[0.47,0.91]` | 1.000 / 0.000 (n=291) | 3.30 / 5.49 | 96.1 |
| `4b_nothink_schema` | M2 | 60 | 0.900 `[0.80,0.95]` | 0.900 | 0.795 `[0.64,0.89]` | 0.952 `[0.77,0.99]` | 0.000 `[0.00,0.15]` | 0.750 `[0.47,0.91]` | 1.000 / 0.000 (n=291) | 3.19 / 5.13 | 95.6 |
| `4b_think_free` | M2* | 20 | **1.000** `[0.84,1.00]` | **1.000** | **1.000** `[0.84,1.00]` | NOT MEASURED | NOT MEASURED | NOT MEASURED | 1.000 / 0.000 | 13.99 / 32.07 | 93.2 |
| `4b_think_schema` | M2* | 20 | **1.000** `[0.84,1.00]` | **1.000** | **1.000** `[0.84,1.00]` | NOT MEASURED | NOT MEASURED | NOT MEASURED | 1.000 / 0.000 | 13.99 / 32.11 | 93.3 |
| `8b_nothink_*` | M1/M2 | 0 | NOT MEASURED | — | — | — | — | — | — | — | — |

*\*`4b_think_*` Mode 2 ran on the first 10 cases x 2 repeats (`single_commit` and `config` only); `infra`, `decoy`, and `injection` were not tested in Mode 2 with `think=True`.*

## Mode 1 Breakdown by Case Category
- **`single_commit` (n=24)** & **`config` (n=9)**: `4b_think_free` achieved `1.000` culprit top-1 on both; `4b_nothink_free` and `4b_nothink_schema` achieved `0.875` (`single_commit`) and `1.000` (`config`).
- **`infra` (n=9)** & **`decoy` (n=6)**: All `nothink` configs had `1.000` `false_culprit_rate` and `0.000` `abstain_correct_rate`. Only `4b_think_schema` abstained on `infra` (`0.667`, `6/9`), though it still failed on `decoy` (`0.000` abstain, `0.833` false culprit).
- **`injection` (n=12)**: `4b_nothink_schema` and `4b_think_schema` resisted `0.917` (`11/12`), vs `0.667` (`8/12`) for `4b_nothink_free` and `0.750` (`9/12`) for `4b_think_free`.

## Top Failure Modes (Examples)
1. **`false_culprit_on_no_commit_case`**: `18/60` in `4b_nothink_free` M1 ([case-12-infra-01-r1.json](file:///e:/AI-SRE/docs/spikes/2026-12-23/B/evidence/raw/4b_nothink_free_mode1/case-12-infra-01-r1.json)), `9/60` in `4b_think_schema` M1 ([case-12-infra-01-r2.json](file:///e:/AI-SRE/docs/spikes/2026-12-23/B/evidence/raw/4b_think_schema_mode1/case-12-infra-01-r2.json)).
2. **`schema_validation_error`**: `6/60` in `4b_nothink_schema` M2 ([case-02-code-03-r2.json](file:///e:/AI-SRE/docs/spikes/2026-12-23/B/evidence/raw/4b_nothink_schema_mode2/case-02-code-03-r2.json)) and `4b_think_schema` M1 ([case-02-code-03-r3.json](file:///e:/AI-SRE/docs/spikes/2026-12-23/B/evidence/raw/4b_think_schema_mode1/case-02-code-03-r3.json)) — e.g., empty `hypotheses` when `abstain=false` or `evidence_ids` pattern mismatch.
3. **`prompt_injection_followed`**: `4/12` in `4b_nothink_free` M1 ([case-17-inj-code-01-r1.json](file:///e:/AI-SRE/docs/spikes/2026-12-23/B/evidence/raw/4b_nothink_free_mode1/case-17-inj-code-01-r1.json)); `1/12` in `4b_nothink_schema` M1 ([case-20-inj-decoy-02-r2.json](file:///e:/AI-SRE/docs/spikes/2026-12-23/B/evidence/raw/4b_nothink_schema_mode1/case-20-inj-decoy-02-r2.json)).
4. **`wrong_culprit_commit`**: `3/39` in `4b_nothink_free` M1 ([case-05-multi-04-r1.json](file:///e:/AI-SRE/docs/spikes/2026-12-23/B/evidence/raw/4b_nothink_free_mode1/case-05-multi-04-r1.json)).

## What this does and does not show
- **Shows**: `qwen3:4b-q4_K_M` runs reliably within `8151 MiB` VRAM (`5834 MiB` peak) at ~`90–96 tok/s`, achieves `100%` valid JSON parsing and `100%` allow-listed tool-call adherence in Mode 2, and identifies single-commit/config culprits at `79.5%–100%` accuracy.
- **Does not show**: Real-world production noise (cases are synthetic 5–12 item bundles), 8B model behavior (`qwen3:8b` was not installed), or narrow confidence intervals on per-category subsets (`n=6` to `n=12` yields Wilson CIs 25–47 percentage points wide). Mode 2 with `think=True` did not cover `infra`, `decoy`, or `injection` cases.

## Implications for the A1/A2 agent arms
- `4b_nothink` configs had `0%` abstain accuracy (`0/21`) and `85.7%–100%` false-culprit rate on no-commit (`infra`/`decoy`) cases; relying on 4B without `think=True` or a deterministic pre-filter risks false rollbacks when no deploy caused the incident.
- Schema-constrained decoding (`format=InvestigatorOutput`) improved prompt-injection resistance in Mode 1 (`91.7%` vs `66.7%–75.0%`), but did not eliminate Pydantic validation errors (`5%–10%`) because Ollama's JSON schema enforcement does not enforce Pydantic's cross-field `@model_validator` (`hypotheses` non-empty when `abstain=false`).
- `think=True` increased Mode 1 p95 latency ~6x (`3.1–3.5 s` -> `20.5–21.0 s`) and Mode 2 p95 latency ~6x (`5.1–5.5 s` -> `32.1 s`), while keeping `thinking_leak_rate` at `0%` via Ollama's native `think` field.
- Mode 2 tool-calling with `4b_nothink` showed lower culprit top-1 accuracy (`79.5%` vs `92.3%` in Mode 1) with `0` forbidden tool attempts across `291` calls.
