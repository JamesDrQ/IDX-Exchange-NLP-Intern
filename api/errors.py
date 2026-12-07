"""Sanitized HTTP errors. Never serialize exceptions, request input, or SQL."""
from uuid import uuid4

from fastapi.exceptions import RequestValidationError, ResponseValidationError
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

from api.schemas import ErrorDetail, ErrorResponse, ValidationIssue


class APIError(Exception):
    def __init__(self, status: int, code: str, message: str, retry_after=None):
        self.status, self.code, self.message = status, code, message
        self.retry_after = retry_after
        super().__init__(code)


def error_response(request, status, code, message, details=None, retry_after=None):
    request_id = getattr(request.state, "request_id", None) or uuid4().hex
    request.state.error_code = code
    request.state.cache_status = "BYPASS"
    body = ErrorResponse(error=ErrorDetail(code=code, message=message,
        request_id=request_id, details=details or []))
    headers = {"X-Request-ID": request_id}
    if retry_after is not None:
        headers["Retry-After"] = str(max(1, int(retry_after)))
    return JSONResponse(body.model_dump(), status_code=status, headers=headers)


def install_handlers(app):
    @app.exception_handler(APIError)
    async def expected(request, exc):
        return error_response(request, exc.status, exc.code, exc.message, retry_after=exc.retry_after)

    @app.exception_handler(RequestValidationError)
    async def validation(request, exc):
        # Dict keys in loc can be attacker-controlled. Retain only schema names.
        allowed = set(app.state.validation_fields) | {"body", "query", "path", "header"}
        issues = [ValidationIssue(
            location=[part if isinstance(part, int) or part in allowed else "field"
                      for part in err["loc"]], code=err["type"])
            for err in exc.errors()]
        return error_response(request, 422, "INVALID_REQUEST", "Request validation failed", issues)

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        messages = {404: "Route not found", 405: "Method not allowed", 400: "Malformed request"}
        return error_response(request, exc.status_code, "HTTP_ERROR",
                              messages.get(exc.status_code, "Request rejected"))

    @app.exception_handler(ResponseValidationError)
    async def response_error(request, exc):
        return error_response(request, 500, "INVALID_RESPONSE", "The operation could not produce a valid response")

    @app.exception_handler(Exception)
    async def unexpected(request, exc):
        return error_response(request, 500, "INTERNAL_ERROR", "The operation could not be completed")
