"""Actual HTTP acceptance/parity and modest load tests; never print NLP bodies.

Run only against fresh, otherwise idle, authorized local API servers. This is not
a production capacity test. A missing database is reported as unverified.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import http.client
import json
import math
import platform
import statistics
from threading import Barrier
import time
from urllib.parse import urlsplit
from urllib.error import HTTPError
from urllib.request import Request, urlopen

CASES = [
    ("/health", None, 200), ("/ready", None, 200),
    ("/search", {"query": "home with a swimming pool", "top_k": 3}, 200),
    ("/search", {"query": "home with a swimming pool", "method": "bm25", "top_k": 3}, 200),
    ("/parse-query", {"query": "Find 3-bedroom homes in Irvine under $800k"}, 200),
    ("/extract-entities", {"text": "🏡 3 bedrooms and a private pool."}, 200),
    ("/extract-signals", {"listing": {"L_Remarks": "A 3 bedroom home with a private pool."}}, 200),
    ("/classify-intent", {"query": "I want to schedule a tour this weekend"}, 200),
    ("/summarize", {"remarks": "A 3 bedroom home has 2 bathrooms. Enjoy a covered patio.", "method": "hybrid"}, 200),
    ("/check-compliance", {"text": "🏡 No children. Sunny patio."}, 200),
    ("/search/structured", {"query": "Find homes in San Diego under $800k"}, 503),
    ("/search/structured", {"query": "Find homes near a school"}, 200),
]


def call(base, path, payload=None, *, raw=None, headers=None):
    data = raw if raw is not None else None if payload is None else json.dumps(payload).encode()
    req = Request(base + path, data=data, headers={"Content-Type": "application/json", **(headers or {})})
    start = time.perf_counter()
    try:
        response = urlopen(req, timeout=60)
    except HTTPError as exc:
        response = exc
    with response:
        raw_body = response.read()
        body = json.loads(raw_body) if "application/json" in response.headers.get("Content-Type", "") else None
        return {"status": response.status, "cache": response.headers.get("X-Cache"),
                "request_id": response.headers.get("X-Request-ID"),
                "retry_after": response.headers.get("Retry-After"), "body": body,
                "duration_ms": (time.perf_counter() - start) * 1000}


def comparable(body):
    if isinstance(body, dict):
        return {key: comparable(value) for key, value in body.items() if key != "request_id"}
    if isinstance(body, list):
        return [comparable(value) for value in body]
    return body


def assert_parity(left, right):
    if isinstance(left, float) and isinstance(right, (float, int)):
        assert math.isclose(left, right, rel_tol=1e-6, abs_tol=1e-6), "Numeric parity mismatch"
    elif isinstance(left, dict) and isinstance(right, dict):
        assert left.keys() == right.keys(), "Parity fields mismatch"
        for key in left:
            assert_parity(left[key], right[key])
    elif isinstance(left, list) and isinstance(right, list):
        assert len(left) == len(right), "Parity list length mismatch"
        for a, b in zip(left, right):
            assert_parity(a, b)
    else:
        assert left == right, "Inference parity mismatch"


def chunked_body_limit(base):
    url = urlsplit(base)
    connection = http.client.HTTPConnection(url.hostname, url.port, timeout=30)
    try:
        connection.request("POST", "/extract-entities", body=iter([b"x" * 65536] * 5),
                           headers={"Content-Type": "application/json"}, encode_chunked=True)
        response = connection.getresponse()
        assert response.status == 413
        assert json.loads(response.read())["error"]["code"] == "BODY_TOO_LARGE"
    finally:
        connection.close()


def smoke(base, compare=None):
    time.sleep(1.05)
    schema = call(base, "/openapi.json")["body"]
    assert set(schema["paths"]) == {path for path, _, _ in CASES}
    assert call(base, "/docs")["status"] == 200
    time.sleep(1.05)
    results = []
    for path, payload, expected in CASES:
        actual = call(base, path, payload)
        assert actual["status"] == expected, (path, actual["status"])
        if compare:
            other = call(compare, path, payload)
            assert other["status"] == expected
            assert_parity(comparable(actual["body"]), comparable(other["body"]))
        results.append({"endpoint": path, "status": actual["status"], "parity": bool(compare)})
        time.sleep(.14)
    time.sleep(1.05)
    sentinel = "ACCEPTANCE-PRIVATE-SENTINEL"
    errors = [call(base, "/extract-entities", raw=b"x" * 262145),
              call(base, "/extract-entities", raw=b'{"text":'),
              call(base, "/search", {"query": sentinel, "top_k": "3"},
                   headers={"Authorization": sentinel, "Cookie": sentinel}),
              call(base, "/" + sentinel)]
    assert [r["status"] for r in errors] == [413, 422, 422, 404]
    assert sentinel not in json.dumps([r["body"] for r in errors])
    chunked_body_limit(base)
    return {"cases": results, "openapi_routes": 10, "swagger": "passed",
            "body_limit_including_chunked": "passed", "validation_privacy": "passed",
            "live_database": "unverified; disabled; fixture tests required"}


def aggregate(rows, elapsed):
    times = sorted(row["duration_ms"] for row in rows)
    return {"requests": len(rows), "elapsed_seconds": round(elapsed, 3),
            "attempts_per_second": round(len(rows) / elapsed, 3),
            "successful_responses_per_second": round(sum(r["status"] == 200 for r in rows) / elapsed, 3),
            "status_counts": dict(Counter(r["status"] for r in rows)),
            "cache_counts": dict(Counter(r["cache"] for r in rows)),
            "error_counts": dict(Counter(r["body"]["error"]["code"] for r in rows if r["status"] >= 400)),
            "median_ms": round(statistics.median(times), 3),
            "p95_ms": round(times[math.ceil(.95 * len(times)) - 1], 3),
            "max_ms": round(max(times), 3)}


def load(base):
    time.sleep(1.05)
    cache_input = {"text": "Acceptance load: Sunny patio."}
    assert call(base, "/check-compliance", cache_input)["status"] == 200
    time.sleep(1.05)
    reports = {}
    for label, size, waves in (("cached", 10, 3), ("uncached_inference", 10, 3), ("rate_burst", 30, 1)):
        rows = []
        start = time.perf_counter()
        for wave in range(waves):
            barrier = Barrier(size)
            def request(index):
                barrier.wait(timeout=10)
                if label == "uncached_inference":
                    remarks = "A 3 bedroom home has 2 bathrooms. Enjoy a covered patio. " * 320
                    return call(base, "/summarize", {"remarks": remarks + f" Sample {wave}-{index}.", "method": "extractive"})
                return call(base, "/check-compliance", cache_input,
                            headers={"X-Forwarded-For": f"198.51.100.{index + 1}"})
            with ThreadPoolExecutor(max_workers=size) as pool:
                rows.extend(pool.map(request, range(size)))
            # Include recovery pacing in throughput, including after the last wave.
            time.sleep(1.05)
        reports[label] = aggregate(rows, time.perf_counter() - start)
        assert all(r["status"] in (200, 429, 503) for r in rows)
        assert len({r["request_id"] for r in rows}) == len(rows)
        if label == "cached":
            assert all(r["status"] == 200 and r["cache"] == "HIT" for r in rows)
        if label == "rate_burst":
            assert sum(r["status"] != 429 for r in rows) == 10
            assert all(int(r["retry_after"]) >= 1 for r in rows if r["status"] == 429)
    return reports


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8010")
    parser.add_argument("--compare-url")
    parser.add_argument("--skip-load", action="store_true")
    args = parser.parse_args()
    result = {"platform": platform.platform(), "python": platform.python_version(),
              "smoke": smoke(args.base_url.rstrip("/"), args.compare_url),
              "methodology": "One client IP, synchronized HTTP threads, 1.05s pacing included in throughput; synthetic inputs; no production guarantee."}
    if not args.skip_load:
        result["load"] = load(args.base_url.rstrip("/"))
    print(json.dumps(result, indent=2))
