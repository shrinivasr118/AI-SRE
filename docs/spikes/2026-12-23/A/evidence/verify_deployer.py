import json
import subprocess
import sys
import time
from pathlib import Path

import httpx

GATEWAY = "http://localhost:8080"
JAEGER = "http://localhost:16686"
PROM = "http://localhost:9090"

out_dir = Path("docs/spikes/2026-12-23/A/evidence")
ledger = out_dir / "deploy_ledger.jsonl"

print("Running deployer for orders at HEAD...")
proc = subprocess.run(  # noqa: S603
    [
        sys.executable,
        "-m",
        "infra.deployer",
        "orders",
        "--commit",
        "HEAD",
        "--kind",
        "code",
        "--actor",
        "agent",
        "--ledger",
        str(ledger),
    ],
    check=True,
    text=True,
    capture_output=True,
)
t0 = time.monotonic()
ev = json.loads(proc.stdout.strip())
sha = ev["commit_sha"]
print(f"Deployer returned at t0=0.00s, commit_sha={sha}")

jaeger_delay = None
prom_delay = None

with httpx.Client(timeout=5.0) as client:
    for i in range(1, 121):
        try:
            client.get(f"{GATEWAY}/api/orders/{(i % 100) + 1}")
        except Exception:  # noqa: S110
            pass

        elapsed = time.monotonic() - t0

        if jaeger_delay is None:
            try:
                traces = client.get(
                    f"{JAEGER}/api/traces",
                    params={"service": "orders", "limit": 20, "lookback": "5m"},
                ).json()["data"]
                for tr in traces:
                    for p in tr.get("processes", {}).values():
                        if p.get("serviceName") == "orders":
                            for tag in p.get("tags", []):
                                if tag.get("key") == "service.version" and tag.get("value") == sha:
                                    jaeger_delay = elapsed
                                    break
            except Exception:  # noqa: S110
                pass

        if prom_delay is None:
            try:
                q = (
                    "traces_span_metrics_calls_total"
                    f'{{service_name="orders",service_version="{sha}"}}'
                )
                res = (
                    client.get(f"{PROM}/api/v1/query", params={"query": q})
                    .json()["data"]["result"]
                )
                if res:
                    prom_delay = elapsed
            except Exception:  # noqa: S110
                pass

        if jaeger_delay is not None and prom_delay is not None:
            break
        time.sleep(1.0)

result = {
    "commit_sha": sha,
    "jaeger_version_delay_s": round(jaeger_delay, 2) if jaeger_delay is not None else None,
    "prom_version_delay_s": round(prom_delay, 2) if prom_delay is not None else None,
}
print("RESULT:", json.dumps(result))
(out_dir / "deployer_verify.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
