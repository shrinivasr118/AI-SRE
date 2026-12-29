import json
import math
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx

GIT = shutil.which("git") or "git"

GATEWAY = "http://localhost:8080"
JAEGER = "http://localhost:16686"
PROM = "http://localhost:9090"
SHOPLAB = Path("shoplab")
ORDERS_MAIN = SHOPLAB / "services" / "orders" / "main.py"
OUT_DIR = Path("docs/spikes/2026-12-23/A/evidence")
LEDGER = OUT_DIR / "deploy_ledger.jsonl"

SLEEP_SNIPPET = "    import asyncio; await asyncio.sleep(1.5)  # spike-A latency injection\n"


def percentile(vals: list[float], q: float) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(math.ceil(q * len(s))) - 1))
    return s[idx]


def query_jaeger_p95_30s(client: httpx.Client) -> float | None:
    now_us = int(time.time() * 1_000_000)
    cutoff_us = now_us - 30_000_000
    r = client.get(
        f"{JAEGER}/api/traces",
        params={"service": "orders", "lookback": "1m", "limit": 200},
        timeout=5.0,
    )
    r.raise_for_status()
    durs: list[float] = []
    seen = set()
    for tr in r.json().get("data", []):
        procs = tr.get("processes", {})
        for sp in tr.get("spans", []):
            sid = sp["spanID"]
            if sid in seen:
                continue
            seen.add(sid)
            if procs.get(sp["processID"], {}).get("serviceName") != "orders":
                continue
            if sp["startTime"] < cutoff_us:
                continue
            tags = {t["key"]: t["value"] for t in sp.get("tags", [])}
            if tags.get("span.kind") == "server":
                durs.append(sp["duration"] / 1000.0)
    return percentile(durs, 0.95)


def query_prom_p95(client: httpx.Client, window: str) -> float | None:
    q = (
        f'histogram_quantile(0.95, sum by (le, service_name) '
        f'(rate(traces_span_metrics_duration_milliseconds_bucket{{span_kind="SPAN_KIND_SERVER",service_name="orders"}}[{window}])))'
    )
    r = client.get(f"{PROM}/api/v1/query", params={"query": q}, timeout=5.0)
    r.raise_for_status()
    res = r.json()["data"]["result"]
    if not res:
        return None
    val = float(res[0]["value"][1])
    return None if math.isnan(val) else val


class ProbeRunner:
    def __init__(self) -> None:
        self.stop_event = threading.Event()
        self.lock = threading.Lock()
        self.samples: list[dict] = []
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        self._thread.join(timeout=15.0)

    def _run(self) -> None:
        with httpx.Client(timeout=10.0) as client:
            next_t = time.monotonic()
            while not self.stop_event.is_set():
                t0 = time.monotonic()
                wall = time.time()
                lat_ms = None
                status = None
                try:
                    resp = client.get(f"{GATEWAY}/api/orders/1")
                    lat_ms = (time.monotonic() - t0) * 1000.0
                    status = resp.status_code
                except Exception:
                    lat_ms = (time.monotonic() - t0) * 1000.0
                    status = -1
                with self.lock:
                    self.samples.append(
                        {"mono": t0, "wall": wall, "latency_ms": round(lat_ms, 2), "status": status}
                    )
                next_t += 1.0
                sleep_s = next_t - time.monotonic()
                if sleep_s > 0:
                    self.stop_event.wait(sleep_s)

    def latest_since(self, t0: float) -> list[dict]:
        with self.lock:
            return [s for s in self.samples if s["mono"] >= t0]


def deploy_orders(kind: str) -> float:
    subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-m",
            "infra.deployer",
            "orders",
            "--commit",
            "HEAD",
            "--kind",
            kind,
            "--actor",
            "agent",
            "--ledger",
            str(LEDGER),
        ],
        check=True,
        text=True,
        capture_output=True,
    )
    return time.monotonic()


def wait_for_condition(
    probe: ProbeRunner,
    t0: float,
    mode: str,
    timeout_s: float = 240.0,
) -> dict[str, float | None]:
    """mode='detect' waits for >1000ms; mode='recover' waits for <200ms."""
    crossed: dict[str, float | None] = {
        "probe": None,
        "trace_p95": None,
        "prom_p95_1m": None,
        "prom_p95_30s": None,
    }
    with httpx.Client(timeout=5.0) as client:
        while time.monotonic() - t0 < timeout_s:
            now = time.monotonic()
            # Check probe
            if crossed["probe"] is None:
                for s in probe.latest_since(t0):
                    if mode == "detect" and s["latency_ms"] > 1000.0:
                        crossed["probe"] = round(s["mono"] - t0, 2)
                        break
                    if mode == "recover" and s["status"] == 200 and s["latency_ms"] < 200.0:
                        crossed["probe"] = round(s["mono"] - t0, 2)
                        break

            # Check Jaeger trace p95 (last 30s)
            if crossed["trace_p95"] is None:
                try:
                    tp = query_jaeger_p95_30s(client)
                    if tp is not None:
                        if (mode == "detect" and tp > 1000.0) or (mode == "recover" and tp < 200.0):
                            crossed["trace_p95"] = round(now - t0, 2)
                except Exception:  # noqa: S110
                    pass

            # Check Prom p95 1m and 30s
            for key, win in (("prom_p95_1m", "1m"), ("prom_p95_30s", "30s")):
                if crossed[key] is None:
                    try:
                        pp = query_prom_p95(client, win)
                        if pp is not None and (
                            (mode == "detect" and pp > 1000.0)
                            or (mode == "recover" and pp < 200.0)
                        ):
                            crossed[key] = round(now - t0, 2)
                    except Exception:  # noqa: S110
                        pass

            if all(v is not None for v in crossed.values()):
                break
            time.sleep(1.0)
    return crossed


def run_trials(trials: int = 3, out_name: str = "latency_exp.json") -> None:
    probe = ProbeRunner()
    probe.start()
    print("Warming up probe for 20s...")
    time.sleep(20.0)

    results = []
    try:
        for k in range(1, trials + 1):
            print(f"\n=== Trial {k}/{trials}: Injecting 1.5s sleep ===")
            orig = ORDERS_MAIN.read_text(encoding="utf-8")
            target = "async def get_order(order_id: int):\n"
            if target not in orig:
                raise RuntimeError(f"Expected target not found in {ORDERS_MAIN}")
            patched = orig.replace(target, target + SLEEP_SNIPPET, 1)
            ORDERS_MAIN.write_text(patched, encoding="utf-8")
            subprocess.run(  # noqa: S603
                [GIT, "-C", str(SHOPLAB), "add", "services/orders/main.py"],
                check=True,
            )
            subprocess.run(  # noqa: S603
                [
                    GIT,
                    "-C",
                    str(SHOPLAB),
                    "commit",
                    "-m",
                    f"spike-A: inject 1.5s sleep (trial {k})",
                ],
                check=True,
            )

            t0_deploy = deploy_orders("code")
            print(f"Trial {k} slow deploy returned at t0")
            detect = wait_for_condition(probe, t0_deploy, "detect", timeout_s=240.0)
            print(f"Trial {k} detect: {detect}")

            # Wait 10s to let windows settle high before revert
            time.sleep(10.0)

            print(f"=== Trial {k}/{trials}: Reverting 1.5s sleep ===")
            subprocess.run(  # noqa: S603
                [GIT, "-C", str(SHOPLAB), "revert", "--no-edit", "HEAD"],
                check=True,
            )
            t0_revert = deploy_orders("rollback")
            print(f"Trial {k} revert deploy returned at t0")
            recover = wait_for_condition(probe, t0_revert, "recover", timeout_s=240.0)
            print(f"Trial {k} recover: {recover}")

            results.append({"trial": k, "detect_s": detect, "recover_s": recover})
            # Wait 15s between trials so all windows are clean
            time.sleep(15.0)
    finally:
        probe.stop()

    out = {"trials": results, "probe_sample_count": len(probe.samples)}
    (OUT_DIR / out_name).write_text(json.dumps(out, indent=2), encoding="utf-8")
    (OUT_DIR / f"{out_name}.probes.json").write_text(json.dumps(probe.samples), encoding="utf-8")
    print("\nFINAL:", json.dumps(out, indent=2))


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    name = sys.argv[2] if len(sys.argv) > 2 else "latency_exp.json"
    run_trials(trials=n, out_name=name)
