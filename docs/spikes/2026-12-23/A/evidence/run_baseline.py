import json
import math
import time
from collections import defaultdict
from pathlib import Path

import httpx

GATEWAY = "http://localhost:8080"
JAEGER = "http://localhost:16686"
PROM = "http://localhost:9090"

DURATION_S = 300
RPS = 5.0
INTERVAL = 1.0 / RPS

out_path = Path("docs/spikes/2026-12-23/A/evidence/baseline_result.json")

t_start_wall = time.time()
t_start = time.monotonic()
next_tick = t_start

req_count = 0
status_counts: dict[str, int] = defaultdict(int)
client_latencies_ms: list[float] = []

with httpx.Client(timeout=10.0) as client:
    i = 0
    while True:
        now = time.monotonic()
        if now - t_start >= DURATION_S:
            break
        item_id = (i % 100) + 1
        i += 1
        req_t0 = time.monotonic()
        try:
            r = client.get(f"{GATEWAY}/api/orders/{item_id}")
            lat_ms = (time.monotonic() - req_t0) * 1000.0
            client_latencies_ms.append(lat_ms)
            status_counts[str(r.status_code)] += 1
        except Exception as e:
            status_counts[f"exc:{type(e).__name__}"] += 1
        req_count += 1

        next_tick += INTERVAL
        sleep_s = next_tick - time.monotonic()
        if sleep_s > 0:
            time.sleep(sleep_s)

t_end_wall = time.time()

# Wait 6s so final spans flush and Prometheus scrapes
time.sleep(6.0)

def prom_query(expr: str):
    r = httpx.get(f"{PROM}/api/v1/query", params={"query": expr}, timeout=10.0)
    r.raise_for_status()
    return r.json()["data"]["result"]

prom_p95_5m = prom_query(
    'histogram_quantile(0.95, sum by (le, service_name) '
    '(rate(traces_span_metrics_duration_milliseconds_bucket{span_kind="SPAN_KIND_SERVER"}[5m])))'
)
prom_p95_1m = prom_query(
    'histogram_quantile(0.95, sum by (le, service_name) '
    '(rate(traces_span_metrics_duration_milliseconds_bucket{span_kind="SPAN_KIND_SERVER"}[1m])))'
)
prom_calls_5m = prom_query(
    "sum by (service_name) ("
    'increase(traces_span_metrics_calls_total{span_kind="SPAN_KIND_SERVER"}[5m]))'
)
prom_err_5m = prom_query(
    "sum by (service_name) ("
    "increase(traces_span_metrics_calls_total{"
    'span_kind="SPAN_KIND_SERVER",status_code="STATUS_CODE_ERROR"}[5m]))'
)

def parse_prom_by_service(res):
    out = {}
    for row in res:
        svc = row["metric"].get("service_name", "unknown")
        val = float(row["value"][1])
        out[svc] = None if math.isnan(val) else round(val, 3)
    return out

calls_map = parse_prom_by_service(prom_calls_5m)
err_map = parse_prom_by_service(prom_err_5m)
prom_err_rate = {}
for svc, total in calls_map.items():
    errs = err_map.get(svc, 0.0) or 0.0
    prom_err_rate[svc] = round(errs / total, 6) if total and total > 0 else 0.0

# Jaeger traces over the 5-minute window
start_us = int(t_start_wall * 1_000_000)
end_us = int(t_end_wall * 1_000_000)

jaeger_durations: dict[str, list[float]] = defaultdict(list)
jaeger_errors: dict[str, list[dict]] = defaultdict(list)

for svc in ("gateway", "orders", "inventory"):
    r = httpx.get(
        f"{JAEGER}/api/traces",
        params={"service": svc, "start": start_us, "end": end_us, "limit": 2000},
        timeout=20.0,
    )
    r.raise_for_status()
    traces = r.json()["data"]
    seen_spans = set()
    for tr in traces:
        procs = tr.get("processes", {})
        for sp in tr.get("spans", []):
            span_id = sp["spanID"]
            if span_id in seen_spans:
                continue
            seen_spans.add(span_id)
            svc_name = procs.get(sp["processID"], {}).get("serviceName")
            if svc_name != svc:
                continue
            tags = {t["key"]: t["value"] for t in sp.get("tags", [])}
            if tags.get("span.kind") != "server":
                continue
            jaeger_durations[svc].append(sp["duration"] / 1000.0)  # us -> ms
            http_code = tags.get("http.status_code")
            is_err = (
                tags.get("error") is True
                or tags.get("otel.status_code") == "ERROR"
                or (isinstance(http_code, int) and http_code >= 500)
            )
            if is_err:
                jaeger_errors[svc].append({"spanID": span_id, "tags": tags})

def percentile(vals: list[float], q: float) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(math.ceil(q * len(s))) - 1))
    return round(s[idx], 3)

jaeger_summary = {}
for svc in ("gateway", "orders", "inventory"):
    durs = jaeger_durations[svc]
    errs = jaeger_errors[svc]
    jaeger_summary[svc] = {
        "server_span_count": len(durs),
        "p95_ms": percentile(durs, 0.95),
        "error_count": len(errs),
        "error_rate": round(len(errs) / len(durs), 6) if durs else None,
        "sample_errors": errs[:5],
    }

result = {
    "duration_s": DURATION_S,
    "rps": RPS,
    "total_requests": req_count,
    "status_counts": dict(status_counts),
    "client_p95_ms": percentile(client_latencies_ms, 0.95),
    "prometheus": {
        "p95_5m_ms": parse_prom_by_service(prom_p95_5m),
        "p95_1m_ms": parse_prom_by_service(prom_p95_1m),
        "calls_5m": calls_map,
        "errors_5m": err_map,
        "error_rate": prom_err_rate,
    },
    "jaeger": jaeger_summary,
}
out_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps(result, indent=2))
