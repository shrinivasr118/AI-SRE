import time

import httpx
import pytest

pytestmark = pytest.mark.smoke

GATEWAY = "http://localhost:8080"
JAEGER = "http://localhost:16686"
PROM = "http://localhost:9090"
EXPECTED = {"gateway", "orders", "inventory"}


def _wait(fn, timeout=60, step=2):
    end = time.time() + timeout
    last = None
    while time.time() < end:
        try:
            last = fn()
            if last:
                return last
        except Exception as e:  # services may still be starting
            last = e
        time.sleep(step)
    pytest.fail(f"timed out, last result: {last!r}")


def _traffic(n=30):
    for i in range(1, n + 1):
        httpx.get(f"{GATEWAY}/api/orders/{i}", timeout=10)


def test_request_through_stack():
    r = _wait(lambda: httpx.get(f"{GATEWAY}/api/orders/1", timeout=10))
    assert r.status_code == 200
    assert r.json()["item"]["id"] == 1


def test_unknown_item_is_404_not_500():
    assert httpx.get(f"{GATEWAY}/api/orders/99999", timeout=10).status_code == 404


def test_one_trace_spans_three_services():
    _traffic()

    def check():
        data = httpx.get(
            f"{JAEGER}/api/traces",
            params={"service": "gateway", "limit": 50, "lookback": "1h"},
            timeout=10,
        ).json()["data"]
        return any(EXPECTED <= {p["serviceName"] for p in t["processes"].values()} for t in data)

    _wait(check)


def test_p95_per_service_in_prometheus():
    _traffic()
    q = (
        "histogram_quantile(0.95, sum by (le, service_name) "
        '(rate(traces_span_metrics_duration_milliseconds_bucket{span_kind="SPAN_KIND_SERVER"}[1m])))'
    )

    def check():
        res = httpx.get(
            f"{PROM}/api/v1/query",
            params={"query": q},
            timeout=10,
        ).json()["data"]["result"]
        return EXPECTED <= {r["metric"]["service_name"] for r in res}

    _wait(check, timeout=90)


def test_404_is_not_a_server_error():
    for _ in range(40):
        assert httpx.get(f"{GATEWAY}/api/orders/99999", timeout=10).status_code == 404
    time.sleep(15)  # at least two scrapes
    base = 'sum(increase(traces_span_metrics_calls_total{span_kind="SPAN_KIND_SERVER"}[1m]))'
    err = (
        "sum(increase(traces_span_metrics_calls_total"
        '{span_kind="SPAN_KIND_SERVER",status_code="STATUS_CODE_ERROR"}[30s]))'
    )

    def q(expr):
        return httpx.get(
            f"{PROM}/api/v1/query",
            params={"query": expr},
            timeout=10,
        ).json()["data"]["result"]

    assert q(base), "no server-span calls found: metric name probably differs, fix the query first"
    res = q(err)
    assert not res or float(res[0]["value"][1]) == 0.0
