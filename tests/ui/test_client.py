import json

import httpx
import pytest

from ui.client import APIClient, APIProblem, api_url


def client(handler, observer=None):
    return APIClient("http://test/api", transport=httpx.MockTransport(handler), observer=observer)


def test_validated_success_and_content_free_metrics():
    seen = []
    def handler(request):
        assert request.url.path == "/api/health"
        return httpx.Response(200, json={"status": "ok", "version": "test"}, headers={"X-Cache": "HIT"})
    with client(handler, seen.append) as api:
        reply = api.request("/health")
    assert reply.data["status"] == "ok" and reply.cache == "HIT"
    assert set(seen[0]) == {"endpoint", "status", "ok", "elapsed_ms", "cache"}
    assert seen[0]["ok"] and seen[0]["elapsed_ms"] >= 0


@pytest.mark.parametrize("status", [413, 422, 429, 500, 503, 302])
def test_failures_do_not_display_server_content(status):
    seen = []
    with client(lambda request: httpx.Response(status, text="PRIVATE SENTINEL", headers={"Retry-After": "2"}), seen.append) as api:
        with pytest.raises(APIProblem) as caught:
            api.request("/search", {"query": "PRIVATE INPUT"})
    assert "PRIVATE" not in str(caught.value)
    assert not seen[0]["ok"] and "PRIVATE" not in json.dumps(seen)
    if status == 429:
        assert caught.value.retry_after == 2


@pytest.mark.parametrize("body", [b"not json", b'{}', b'{"status":"ok","version":3}'])
def test_malformed_success_is_a_safe_error(body):
    with client(lambda request: httpx.Response(200, content=body)) as api:
        with pytest.raises(APIProblem, match="invalid response"):
            api.request("/health")


def test_degraded_readiness_is_available_for_capability_gating():
    body = {"status": "not_ready", "capabilities": {}, "database": {
        "ready": False, "required": True, "reason_code": "DATABASE_UNAVAILABLE", "mode": "mysql"}}
    with client(lambda request: httpx.Response(503, json=body)) as api:
        assert api.request("/ready").data == body


@pytest.mark.parametrize("exception,code", [(httpx.ConnectError, "CONNECTION"), (httpx.ReadTimeout, "TIMEOUT")])
def test_connection_and_timeout(exception, code):
    def handler(request):
        raise exception("private connection details", request=request)
    with client(handler) as api:
        with pytest.raises(APIProblem) as caught:
            api.request("/health")
    assert caught.value.code == code
    assert "private" not in str(caught.value)


@pytest.mark.parametrize("value", ["file:///tmp/x", "http://name:secret@host", "http://host?key=x", "http://host/#x", "http://host:bad", "http://["])
def test_invalid_operator_url(monkeypatch, value):
    monkeypatch.setenv("IDX_API_BASE_URL", value)
    with pytest.raises(ValueError):
        api_url()


def test_default_url(monkeypatch):
    monkeypatch.delenv("IDX_API_BASE_URL", raising=False)
    assert api_url() == "http://127.0.0.1:8000"
