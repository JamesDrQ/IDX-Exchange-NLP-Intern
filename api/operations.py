"""Bounded work admission and privacy-preserving structured request logging."""
import json
import logging
from threading import BoundedSemaphore, Lock

import anyio

from api.errors import APIError

LOGGER = logging.getLogger("idx_nlp.requests")


def configure_logging():
    if not any(getattr(handler, "_idx_request_handler", False) for handler in LOGGER.handlers):
        handler = logging.StreamHandler()
        handler._idx_request_handler = True
        handler.setFormatter(logging.Formatter("%(message)s"))
        LOGGER.addHandler(handler)
    LOGGER.setLevel(logging.INFO)
    LOGGER.propagate = False


def log_request(*, request_id, method, route, status, duration_ms, cache, error_code):
    # Closed field list. Never use exception logging, arbitrary extras, request
    # repr(), headers, URL/query string, IP address, or response/body content.
    LOGGER.info(json.dumps(dict(request_id=request_id, method=method, route=route,
        status=status, duration_ms=round(max(0, duration_ms), 3), cache=cache,
        error_code=error_code), separators=(",", ":"), allow_nan=False))


class WorkGate:
    """No unbounded admission queue; independent readiness and inference gates."""
    def __init__(self, capacity, code="INFERENCE_BUSY"):
        self._slots = BoundedSemaphore(capacity)
        self._threads = anyio.CapacityLimiter(capacity)
        self.code = code

    async def run(self, function):
        if not self._slots.acquire(blocking=False):
            raise APIError(503, self.code, "Processing capacity is temporarily exhausted", retry_after=1)
        state = {"started": False, "released": False, "cancelled": False}
        lock = Lock()

        def execute():
            with lock:
                if state["cancelled"]:
                    return None
                state["started"] = True
            try:
                return function()
            finally:
                with lock:
                    if not state["released"]:
                        state["released"] = True
                        self._slots.release()

        try:
            return await anyio.to_thread.run_sync(execute, limiter=self._threads, abandon_on_cancel=False)
        finally:
            # Even direct asyncio cancellation must not free a running worker's
            # slot. If cancelled before dispatch, a late worker skips execution.
            with lock:
                if not state["started"] and not state["released"]:
                    state["cancelled"] = state["released"] = True
                    self._slots.release()
