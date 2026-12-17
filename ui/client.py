"""Bounded, validated HTTP adapter for the unchanged Week 10 API."""
from dataclasses import dataclass
import os
from time import perf_counter
from urllib.parse import urlsplit

import httpx
from pydantic import ValidationError

from api import schemas


CONTRACTS = {
    "/health": schemas.HealthResponse,
    "/ready": schemas.ReadyResponse,
    "/search": schemas.SearchResponse,
    "/search/structured": schemas.StructuredResponse,
    "/parse-query": schemas.ParseResponse,
    "/classify-intent": schemas.IntentResponse,
    "/summarize": schemas.SummaryResponse,
    "/extract-entities": schemas.EntitiesResponse,
    "/extract-signals": schemas.SignalsResponse,
    "/check-compliance": schemas.ComplianceResponse,
}


def api_url():
    """Operator configuration only: never accept a target URL from a visitor."""
    value = os.environ.get("IDX_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    try:
        parsed = urlsplit(value)
        valid = (parsed.scheme in {"http", "https"} and parsed.hostname
                 and not parsed.username and not parsed.password
                 and not parsed.query and not parsed.fragment)
        parsed.port
    except ValueError:
        valid = False
    if not valid:
        raise ValueError("IDX_API_BASE_URL must be an HTTP(S) URL without credentials, query, or fragment.")
    return value


@dataclass
class Reply:
    data: dict
    elapsed_ms: float
    cache: str
    request_id: str


class APIProblem(Exception):
    def __init__(self, message, *, code="UNAVAILABLE", status=0, retry_after=None):
        super().__init__(message)
        self.code, self.status, self.retry_after = code, status, retry_after


class APIClient:
    def __init__(self, base_url, *, observer=None, transport=None):
        self.observer = observer
        self.http = httpx.Client(base_url=base_url + "/", transport=transport,
            timeout=httpx.Timeout(30, connect=3), trust_env=False, follow_redirects=False)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.http.close()

    def request(self, path, payload=None):
        contract = CONTRACTS[path]
        started, status, cache, ok = perf_counter(), 0, "BYPASS", False
        try:
            response = (self.http.get(path.lstrip("/")) if payload is None else
                        self.http.post(path.lstrip("/"), json=payload))
            status = response.status_code
            cache = response.headers.get("X-Cache", "BYPASS")
            if status >= 400 and not (path == "/ready" and status == 503):
                messages = {
                    413: "This input is too large. Shorten it and try again.",
                    422: "The API could not accept this input. Check the values and try again.",
                    429: "The API is receiving too many requests. Wait briefly and try again.",
                    503: "This capability is temporarily unavailable. Refresh the service status and try again.",
                }
                retry = response.headers.get("Retry-After", "")
                raise APIProblem(messages.get(status, "The API request failed. Try again or check the service."),
                    status=status, code=f"HTTP_{status}",
                    retry_after=int(retry) if retry.isdigit() and len(retry) < 6 else None)
            if status not in (200, 503):
                raise APIProblem("The API returned an unexpected response.", code="INVALID_RESPONSE", status=status)
            try:
                data = contract.model_validate(response.json()).model_dump(exclude_unset=True)
            except (ValueError, ValidationError):
                raise APIProblem("The API returned an invalid response. Check that the Week 10 API is running.",
                                 code="INVALID_RESPONSE", status=status) from None
            ok = True
            return Reply(data, (perf_counter() - started) * 1000, cache,
                         response.headers.get("X-Request-ID", ""))
        except httpx.TimeoutException:
            raise APIProblem("The API took too long to respond. Try again after checking the service.", code="TIMEOUT") from None
        except httpx.RequestError:
            raise APIProblem("Cannot reach the API. Start the API, then refresh the service status.", code="CONNECTION") from None
        finally:
            if self.observer:
                self.observer({"endpoint": path, "status": status, "ok": ok,
                    "elapsed_ms": round((perf_counter() - started) * 1000, 2), "cache": cache})
