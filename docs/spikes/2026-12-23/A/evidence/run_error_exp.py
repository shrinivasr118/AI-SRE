import json
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx

GIT = shutil.which("git") or "git"

GATEWAY = "http://localhost:8080"
PROM = "http://localhost:9090"
SHOPLAB = Path("shoplab")
ORDERS_MAIN = SHOPLAB / "services" / "orders" / "main.py"
OUT_DIR = Path("docs/spikes/2026-12-23/A/evidence")
LEDGER = OUT_DIR / "deploy_ledger.jsonl"

COUNTER_DECL = "_spike_req_counter = 0  # spike-A error injection\n"
ERROR_SNIPPET = (
    "    global _spike_req_counter; _spike_req_counter += 1\n"
    "    if _spike_req_counter % 10 == 0:\n"
    '        raise RuntimeError("spike-A injected 5xx")\n'
)


def query_prom_error_ratio(client: httpx.Client, window: str) -> float | None:
    tot_q = (
        f'sum(rate(traces_span_metrics_calls_total'
        f'{{service_name="orders",span_kind="SPAN_KIND_SERVER"}}[{window}]))'
    )
    err_q = (
        f'sum(rate(traces_span_metrics_calls_total'
        f'{{service_name="orders",span_kind="SPAN_KIND_SERVER",status_code="STATUS_CODE_ERROR"}}[{window}]))'
    )
    r_tot = (
        client.get(f"{PROM}/api/v1/query", params={"query": tot_q}, timeout=5.0)
        .json()["data"]["result"]
    )
    if not r_tot:
        return None
    tot = float(r_tot[0]["value"][1])
    if tot <= 0:
        return None
    r_err = (
        client.get(f"{PROM}/api/v1/query", params={"query": err_q}, timeout=5.0)
        .json()["data"]["result"]
    )
    err = float(r_err[0]["value"][1]) if r_err else 0.0
    return err / tot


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
                try:
                    resp = client.get(f"{GATEWAY}/api/orders/1")
                    status = resp.status_code
                except Exception:
                    status = -1
                with self.lock:
                    self.samples.append({"mono": t0, "wall": time.time(), "status": status})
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


def wait_for_detect(
    probe: ProbeRunner, t0: float, timeout_s: float = 240.0
) -> dict[str, float | None]:
    crossed: dict[str, float | None] = {"probe": None, "prom_err_1m": None, "prom_err_30s": None}
    with httpx.Client(timeout=5.0) as client:
        while time.monotonic() - t0 < timeout_s:
            now = time.monotonic()
            if crossed["probe"] is None:
                for s in probe.latest_since(t0):
                    if s["status"] >= 500 or s["status"] == -1:
                        crossed["probe"] = round(s["mono"] - t0, 2)
                        break
            for key, win in (("prom_err_1m", "1m"), ("prom_err_30s", "30s")):
                if crossed[key] is None:
                    try:
                        ratio = query_prom_error_ratio(client, win)
                        if ratio is not None and ratio > 0.005:
                            crossed[key] = round(now - t0, 2)
                    except Exception:  # noqa: S110
                        pass
            if all(v is not None for v in crossed.values()):
                break
            time.sleep(1.0)
    return crossed


def wait_for_recover(
    probe: ProbeRunner, t0: float, timeout_s: float = 240.0
) -> dict[str, float | None]:
    crossed: dict[str, float | None] = {
        "probe_first_200": None,
        "probe_10_clean": None,
        "prom_err_1m": None,
        "prom_err_30s": None,
    }
    with httpx.Client(timeout=5.0) as client:
        while time.monotonic() - t0 < timeout_s:
            now = time.monotonic()
            since = probe.latest_since(t0)
            if crossed["probe_first_200"] is None:
                for s in since:
                    if s["status"] == 200:
                        crossed["probe_first_200"] = round(s["mono"] - t0, 2)
                        break
            if crossed["probe_10_clean"] is None and len(since) >= 10:
                # find first index where 10 consecutive samples are 200
                for idx in range(len(since) - 9):
                    if all(x["status"] == 200 for x in since[idx : idx + 10]):
                        crossed["probe_10_clean"] = round(since[idx + 9]["mono"] - t0, 2)
                        break
            for key, win in (("prom_err_1m", "1m"), ("prom_err_30s", "30s")):
                if crossed[key] is None:
                    try:
                        ratio = query_prom_error_ratio(client, win)
                        if ratio is not None and ratio == 0.0:
                            crossed[key] = round(now - t0, 2)
                    except Exception:  # noqa: S110
                        pass
            if all(v is not None for v in crossed.values()):
                break
            time.sleep(1.0)
    return crossed


def check_404_not_error() -> dict:
    statuses = []
    with httpx.Client(timeout=5.0) as client:
        for _ in range(30):
            r = client.get(f"{GATEWAY}/api/orders/99999")
            statuses.append(r.status_code)
            time.sleep(0.1)
        time.sleep(15.0)
        ratio_30s = query_prom_error_ratio(client, "30s")
        ratio_1m = query_prom_error_ratio(client, "1m")
    return {
        "requests_sent": len(statuses),
        "all_404": all(s == 404 for s in statuses),
        "prom_server_error_ratio_30s": ratio_30s,
        "prom_server_error_ratio_1m": ratio_1m,
        "four_oh_four_counted_as_error": bool((ratio_30s or 0.0) > 0.0 or (ratio_1m or 0.0) > 0.0),
    }


def main() -> None:
    probe = ProbeRunner()
    probe.start()
    print("Warming up probe for 15s...")
    time.sleep(15.0)

    results = []
    try:
        for k in range(1, 4):
            print(f"\n=== Error Trial {k}/3: Injecting 1-in-10 5xx ===")
            orig = ORDERS_MAIN.read_text(encoding="utf-8")
            target = "async def get_order(order_id: int):\n"
            if target not in orig:
                raise RuntimeError(f"Expected target not found in {ORDERS_MAIN}")
            patched = COUNTER_DECL + orig.replace(target, target + ERROR_SNIPPET, 1)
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
                    f"spike-A: inject 1-in-10 5xx (trial {k})",
                ],
                check=True,
            )

            t0_deploy = deploy_orders("code")
            detect = wait_for_detect(probe, t0_deploy, timeout_s=240.0)
            print(f"Trial {k} detect: {detect}")

            time.sleep(10.0)

            print(f"=== Error Trial {k}/3: Reverting 5xx ===")
            subprocess.run(  # noqa: S603
                [GIT, "-C", str(SHOPLAB), "revert", "--no-edit", "HEAD"],
                check=True,
            )
            t0_revert = deploy_orders("rollback")
            recover = wait_for_recover(probe, t0_revert, timeout_s=240.0)
            print(f"Trial {k} recover: {recover}")

            results.append({"trial": k, "detect_s": detect, "recover_s": recover})
            time.sleep(15.0)
    finally:
        probe.stop()

    four_oh_four = check_404_not_error()
    out = {"trials": results, "four_oh_four_check": four_oh_four}
    (OUT_DIR / "error_exp.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("\nFINAL ERROR EXP:", json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
