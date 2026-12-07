"""Read-only HTTP smoke/latency checks against a fresh local API process.

No model training, index building, corpus export, or historical evaluation.
Only timings/statuses are printed. Use an otherwise idle, freshly started API.
"""
import argparse
import json
import math
import platform
import statistics
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def call(base, path, payload=None, headers=None):
    data = None if payload is None else json.dumps(payload).encode()
    request = Request(base + path, data=data,
                      headers={"Content-Type": "application/json", **(headers or {})})
    start = time.perf_counter()
    try:
        response = urlopen(request, timeout=30)
    except HTTPError as exc:
        response = exc
    with response:
        body = response.read()  # Do not print or persist private retrieval bodies.
        return response.status, response.headers, body, (time.perf_counter() - start) * 1000


def summary(values):
    ordered = sorted(values)
    return {"samples": len(values), "median_ms": round(statistics.median(values), 3),
            "mean_ms": round(statistics.mean(values), 3),
            "p95_ms": round(ordered[math.ceil(.95 * len(values)) - 1], 3)}


def run(base, samples, interval):
    for path in ("/health", "/ready", "/docs", "/openapi.json"):
        status, _, _, _ = call(base, path)
        assert status == 200, (path, status)
        time.sleep(interval)
    time.sleep(1.05)
    burst = []
    ids = set()
    for i in range(11):
        status, headers, body, _ = call(base, "/check-compliance", {"text": "HTTP smoke: Sunny patio."},
            {"X-Forwarded-For": f"198.51.100.{i + 1}"})
        burst.append({"status": status, "cache": headers["X-Cache"]})
        ids.add(headers["X-Request-ID"])
        if i == 10:
            assert status == 429 and int(headers["Retry-After"]) >= 1
    assert len(ids) == 11
    assert burst[0] == {"status": 200, "cache": "MISS"}
    assert all(x == {"status": 200, "cache": "HIT"} for x in burst[1:10])
    time.sleep(1.05)
    assert call(base, "/health")[0] == 200
    time.sleep(interval)
    sentinel = "HTTP-PRIVATE-SENTINEL"
    for path, payload, expected in [("/health?token=" + sentinel, None, 200),
            ("/" + sentinel, None, 404),
            ("/search", {"query": "home", sentinel: sentinel}, 422)]:
        status, _, body, _ = call(base, path, payload, {"Authorization": sentinel, "Cookie": sentinel})
        assert status == expected and sentinel.encode() not in body
        time.sleep(interval)
    report = {"platform": platform.platform(), "client_python": platform.python_version(),
              "request_interval_seconds": interval, "http_smoke": "passed", "privacy_error_smoke": "passed",
              "burst_statuses": burst, "distinct_request_ids": len(ids), "latency": {}}
    for endpoint in ("/search", "/summarize"):
        # Each input is identical between its first/second pass. Whitespace variants
        # make exact-text cache keys unique without changing the substantive query.
        if endpoint == "/search":
            inputs = [{"query": "modern home with a swimming pool" + " " * i, "top_k": 3}
                      for i in range(samples)]
        else:
            inputs = [{"remarks": "A 3 bedroom home has 2 bathrooms. Enjoy a covered patio." + " " * i}
                      for i in range(samples)]
        timings = {}
        for expected in ("MISS", "HIT"):
            values = []
            for payload in inputs:
                time.sleep(interval)
                status, headers, _, elapsed = call(base, endpoint, payload)
                assert status == 200 and headers["X-Cache"] == expected, (endpoint, status, headers.get("X-Cache"))
                values.append(elapsed)
            timings[expected.lower()] = summary(values)
        report["latency"][endpoint] = timings
    report["methodology"] = ("Sequential localhost HTTP; models initialized once; first pass response-cache misses, "
        "second pass hits for identical inputs. Includes HTTP/JSON transfer. Internal NLP caches may be warm. "
        "Exact-text whitespace variants provide distinct keys. No concurrency/load or cross-machine guarantee.")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8010")
    parser.add_argument("--samples", type=int, default=20)
    parser.add_argument("--interval", type=float, default=.13)
    args = parser.parse_args()
    if not 5 <= args.samples <= 100 or not .12 <= args.interval <= 1:
        parser.error("Use 5–100 samples and a 0.12–1 second interval")
    print(json.dumps(run(args.base_url.rstrip("/"), args.samples, args.interval), indent=2))
