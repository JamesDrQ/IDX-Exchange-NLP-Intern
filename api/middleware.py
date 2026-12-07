"""Admission, bounded body validation, response metadata, and safe request logs."""
from time import monotonic
from uuid import uuid4

from starlette.requests import Request

from api.errors import error_response
from api.operations import log_request
from api.rate_limit import ClientIdentity


class OperationalBoundary:
    def __init__(self, app, *, owner, settings, routes):
        self.app, self.owner, self.settings = app, owner, settings
        self.identity = ClientIdentity(settings.trusted_proxies)
        self.templates = {(route.path, method): route.path for route in (*owner.routes, *routes)
                          for method in getattr(route, "methods", ())}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        started_at = monotonic()
        state = scope.setdefault("state", {})
        state.update(request_id=uuid4().hex, cache_status="BYPASS", error_code=None)
        request = Request(scope)
        status, started, finished = 499, False, False

        async def send_metadata(message):
            nonlocal status, started, finished
            if message["type"] == "http.response.start":
                status, started = message["status"], True
                message["headers"] = [*(item for item in message.get("headers", [])
                    if item[0].lower() not in {b"x-request-id", b"x-cache"}),
                    (b"x-request-id", state["request_id"].encode()),
                    (b"x-cache", state["cache_status"].encode())]
            elif message["type"] == "http.response.body" and not message.get("more_body", False):
                finished = True
            await send(message)

        try:
            admission = self.owner.state.rate_limiter.admit(self.identity.resolve(scope))
            if not admission.allowed:
                code = 429 if admission.code == "RATE_LIMITED" else 503
                response = error_response(request, code, admission.code,
                    "Request admission is temporarily limited", retry_after=admission.retry_after)
                return await response(scope, receive, send_metadata)

            chunks, size = [], 0
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    state["error_code"] = "CLIENT_DISCONNECTED"
                    return
                chunk = message.get("body", b"")
                size += len(chunk)
                if size > self.settings.max_body_bytes:
                    response = error_response(request, 413, "BODY_TOO_LARGE", "Request body exceeds the configured limit")
                    return await response(scope, receive, send_metadata)
                chunks.append(chunk)
                if not message.get("more_body", False):
                    break
            consumed = False

            async def replay():
                nonlocal consumed
                if consumed:
                    return await receive()
                consumed = True
                return {"type": "http.request", "body": b"".join(chunks), "more_body": False}

            await self.app(scope, replay, send_metadata)
        except Exception:
            # Catch before the server can print unsanitized exception messages.
            state["error_code"] = "INTERNAL_ERROR"
            if not started:
                response = error_response(request, 500, "INTERNAL_ERROR", "The operation could not be completed")
                await response(scope, receive, send_metadata)
            elif not finished:
                await send_metadata({"type": "http.response.body", "body": b"", "more_body": False})
        finally:
            method = scope.get("method", "")
            template = getattr(scope.get("route"), "path", None)
            if template not in self.templates.values():
                template = self.templates.get((scope.get("path"), method), "<unmatched>")
            log_request(request_id=state["request_id"],
                method=method if method in {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE", "CONNECT"} else "OTHER",
                route=template,
                status=status, duration_ms=(monotonic() - started_at) * 1000,
                cache=state["cache_status"], error_code=state["error_code"])
