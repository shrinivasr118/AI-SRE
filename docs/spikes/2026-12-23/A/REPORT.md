# Spike A Report — Deployer Check and Detection/Verification Lag on ShopLab

## Environment & Repository Discovery
- **OS**: Microsoft Windows 11 Home 10.0.26300 (Build 26300) (from [env.txt](file:///e:/AI-SRE/docs/spikes/2026-12-23/A/evidence/env.txt))
- **WSL**: NOT MEASURED (`wsl --version` hung in shell)
- **Docker / Compose**: Docker `29.10.1` (`build c48360f`), Docker Compose `v5.8.1`, `20` CPUs, `16,467,537,920` bytes RAM visible to Docker Desktop
- **Disk Free**: `E:` `56,674,455,552` bytes; `C:` `31,485,485,056` bytes
- **GPU**: NOT MEASURED (`NVIDIA-SMI has failed because you do not have sufficient permissions. Please try running as an administrator.`)
- **Ollama**: `0.40.21`; models: `qwen3:0.6b`, `qwen3:4b-q4_K_M`
- **Repos & Object Formats**:
  - `AI-SRE` (`E:/AI-SRE`): `sha256`, initial `HEAD` `323278ae3c5eab0aeca3d60ba9eaca11e6c2f08daac67c86aa5263c5aaeff733`, branch `spike/A-2026-12-23`. Note: `contracts/deploy_events.schema.json` enforces `^[0-9a-f]{7,40}$`, so full 64-char SHA-256 hashes fail schema validation; short SHAs (e.g. 12 hex chars) pass.
  - `shoplab` (`E:/AI-SRE/shoplab`): `.git` was initially absent (`shoplab/` is gitignored in `AI-SRE`). Initialized a git repo (`sha1`, initial `main` `7879a9bdd0668c73a172b0df3898e7bdbd7ec2b6`) and branched `spike/A-2026-12-23` to run deployer and `git revert` experiments.

## Preconditions
1. **Stack & Smoke Tests**: Neither stack was running at start. Started `shoplab/docker-compose.yml` (`gateway`, `orders`, `inventory`, `postgres`, `redis`, `otel-collector:0.116.1`, `jaeger:1.62.0`, `prometheus:v2.55.1`). Note: `infra/compose.observability.yml` was NOT started because it conflicts on ports `16686` and `9090` and `infra/otel-collector.yaml` does not configure `spanmetrics`. Installed `httpx` into `.venv` and ran `tests/test_shoplab_smoke.py`: **5 passed in 32.53s** ([smoke_test.txt](file:///e:/AI-SRE/docs/spikes/2026-12-23/A/evidence/smoke_test.txt)).
2. **Collector & Prometheus Config in Use** ([shoplab/otel-collector.yaml](file:///e:/AI-SRE/shoplab/otel-collector.yaml), [shoplab/prometheus.yml](file:///e:/AI-SRE/shoplab/prometheus.yml)):
   ```yaml
   connectors:
     spanmetrics:
       histogram:
         explicit:
           buckets: [5ms, 10ms, 25ms, 50ms, 100ms, 250ms, 500ms, 1s, 2500ms, 5s]
   ```
   No `metrics_flush_interval` or `aggregation_temporality` is set in `shoplab/otel-collector.yaml`. Prometheus `global.scrape_interval` is `5s`.

## Step 1 — Deployer
- `infra/deployer.py` did not exist. Implemented [deployer.py](file:///e:/AI-SRE/infra/deployer.py) and [test_deployer.py](file:///e:/AI-SRE/tests/test_deployer.py) (1 passed in [test_deployer.txt](file:///e:/AI-SRE/docs/spikes/2026-12-23/A/evidence/test_deployer.txt)), validating `DeployEvent` lines against [deploy_events.schema.json](file:///e:/AI-SRE/contracts/deploy_events.schema.json).
- Live verification ([deployer_verify.json](file:///e:/AI-SRE/docs/spikes/2026-12-23/A/evidence/deployer_verify.json)):
  - Deploying `orders` at `7879a9bdd066` produced Jaeger spans with `service.version = "7879a9bdd066"` in **6.47 s** after deployer returned.
  - Prometheus `traces_span_metrics_calls_total` **never** received a `service_version` label (`NOT MEASURED` / absent) because `shoplab/otel-collector.yaml` does not list `service.version` in `spanmetrics.dimensions` ([prom_series_orders.json](file:///e:/AI-SRE/docs/spikes/2026-12-23/A/evidence/prom_series_orders.json)).

## Step 2 — 5-Minute Baseline ([baseline_result.json](file:///e:/AI-SRE/docs/spikes/2026-12-23/A/evidence/baseline_result.json))
- Deterministic load: `5.0 RPS` for `300 s` (`1500` requests, item IDs `1..100`, `1500` x `200 OK`, client p95 = `24.632 ms`).
- **Prometheus (5m window)**: `gateway` p95 = `23.717 ms`, `orders` p95 = `23.651 ms`, `inventory` p95 = `24.221 ms`; error rate = `0.0` for all three services.
- **Jaeger (5m SERVER spans)**: `gateway` (`1500` spans, p95 = `21.995 ms`, `0` errors), `orders` (`1500` spans, p95 = `18.063 ms`, `0` errors), `inventory` (`800` spans, p95 = `13.389 ms`, `0` errors).

## Step 3 — Latency Regression (1.5 s sleep in `orders`, n=3)
Metric used: `histogram_quantile(0.95, sum by (le, service_name) (rate(traces_span_metrics_duration_milliseconds_bucket{span_kind="SPAN_KIND_SERVER",service_name="orders"}[W])))` ([latency_exp.json](file:///e:/AI-SRE/docs/spikes/2026-12-23/A/evidence/latency_exp.json)).

| Signal | Detect >1000ms (min / median / max, n) | Recover <200ms (min / median / max, n) |
|---|---|---|
| Direct Probe (1 RPS) | 0.90 / **1.28** / 3.40 s (n=3) | 0.38 / **0.45** / 0.63 s (n=3) |
| Jaeger 30s Trace p95 | 5.88 / **5.95** / 10.78 s (n=3) | 25.95 / **26.16** / 26.39 s (n=3) |
| Prom p95 (`W=1m`) | 40.16 / **57.37** / 58.43 s (n=3) | 59.33 / **64.59** / 69.85 s (n=3) |
| Prom p95 (`W=30s`) | 40.16 / **57.37** / 58.43 s (n=3) | 60.33 / **65.59** / 71.86 s (n=3) |

## Step 4 — Error Regression (1-in-10 unhandled 5xx in `orders`, n=3)
Measured in [error_exp.json](file:///e:/AI-SRE/docs/spikes/2026-12-23/A/evidence/error_exp.json):
- **Detect**: Probe first 5xx: `0.22 / 3.50 / 3.60 s` (n=3); Prom SERVER error ratio (`W=1m` & `W=30s`): `54.46 / 63.33 / 116.98 s` (n=3).
- **Recover**: Probe first 200: `0.42 / 1.36 / 3.75 s` (n=3); Probe 10 consecutive 200s: `9.43 / 10.37 / 10.74 s` (n=3); Prom SERVER error ratio (`W=1m` & `W=30s`): `64.55 / 67.35 / 122.03 s` (n=3).
- **404 Check**: 30 requests to `/api/orders/99999` returned `404`; Prom SERVER error ratio remained `0.0` (`four_oh_four_counted_as_error = false`).

## Step 5 — Collector Flush Experiment
- **Official Docs** (`v0.116.0`, [README.md](https://raw.githubusercontent.com/open-telemetry/opentelemetry-collector-contrib/v0.116.0/connector/spanmetricsconnector/README.md)):
  > `- \`metrics_flush_interval\` (default: \`60s\`): Defines the flush interval of the generated metrics.`
- With `metrics_flush_interval: 5s` ([collector-flush.patch](file:///e:/AI-SRE/docs/spikes/2026-12-23/A/evidence/collector-flush.patch)), `n=1` ([flush_exp.json](file:///e:/AI-SRE/docs/spikes/2026-12-23/A/evidence/flush_exp.json)):
  - **Detect**: Probe `0.34 s`, Jaeger 30s trace p95 `5.90 s`, Prom p95 `W=30s` **`9.06 s`** (down from 40–58 s), Prom p95 `W=1m` `9.06 s`.
  - **Recover**: Probe `3.79 s`, Jaeger 30s trace p95 `26.63 s`, Prom p95 `W=30s` **`35.81 s`** (down from 60–72 s), Prom p95 `W=1m` `63.87 s`.
  - Reverted `shoplab/otel-collector.yaml` and restarted `otel-collector` afterwards.

## What the 30-60 s verification window can and cannot rely on
- **Cannot rely on (with default Collector config)**: Prometheus `spanmetrics` p95 (`W=1m` or `W=30s`) or SERVER error ratio. Because `metrics_flush_interval` defaults to `60s`, Prometheus takes `59.33–71.86 s` to confirm latency recovery and `64.55–122.03 s` to confirm error-ratio recovery, frequently missing a 30–60 s window. It also cannot filter by `service_version` until `service.version` is added to `spanmetrics.dimensions`.
- **Can rely on**: Direct synthetic probes (`0.38–0.63 s` latency recovery; `9.43–10.74 s` for 10 consecutive 200s) and Jaeger 30s rolling trace p95 (`25.95–26.39 s` recovery), both of which reliably confirm recovery inside a **45 s** verification window. If Prometheus is required in-window, setting `metrics_flush_interval: 5s` with `W=30s` brings Prometheus p95 recovery down to `35.81 s`.
