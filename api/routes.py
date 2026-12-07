"""Explicit typed routes, with blocking inference offloaded from the event loop."""
from functools import partial
import json

from fastapi import APIRouter, Request, Response
from pydantic import ValidationError

from api.cache import cache_key
from api.config import VERSION
from api.errors import APIError
from api import schemas as s

ERRORS = {code: {"model": s.ErrorResponse} for code in (400, 404, 405, 413, 422, 429, 500, 503)}
router = APIRouter(responses=ERRORS)

CACHE_MODELS = {
    "search": (s.SearchResponse, True), "parse": (s.ParseResponse, True),
    "extract_entities": (s.EntitiesResponse, False), "extract_signals": (s.SignalsResponse, False),
    "classify": (s.IntentResponse, False), "summarize": (s.SummaryResponse, True),
    "check_compliance": (s.ComplianceResponse, False),
}


async def invoke(request, method, payload=None):
    services = request.app.state.services
    call = getattr(services, method)
    state = request.app.state
    key = None
    if method in CACHE_MODELS and state.settings.cache_enabled:
        key = cache_key(request.scope["route"].path, payload.model_dump(mode="json"), state.cache_version)
        cached = state.cache.get(key)
        if cached is not None:
            request.state.cache_status = "HIT"
            return Response(cached, media_type="application/json")
    try:
        gate = state.readiness_gate if method == "readiness" else state.inference_gate
        result = await gate.run(partial(call, payload) if payload is not None else call)
        if key is None:
            return result
        model, exclude_unset = CACHE_MODELS[method]
        try:
            validated = model.model_validate(result)
            serialized = json.dumps(validated.model_dump(mode="json", exclude_unset=exclude_unset),
                ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
        except (ValidationError, ValueError, TypeError):
            raise APIError(500, "INVALID_RESPONSE", "The operation could not produce a valid response") from None
        request.state.cache_status = "MISS" if state.cache.put(key, serialized) else "BYPASS"
        return Response(serialized, media_type="application/json")
    except APIError:
        raise
    except Exception:
        # Convert before Starlette's server-error middleware can re-raise and
        # make the ASGI server print a potentially sensitive exception message.
        raise APIError(500, "INTERNAL_ERROR", "The operation could not be completed") from None


@router.post("/search", response_model=s.SearchResponse, response_model_exclude_unset=True,
             summary="Rank a frozen text corpus; structured filters are not enforced")
async def search(payload: s.SearchRequest, request: Request):
    return await invoke(request, "search", payload)


@router.post("/search/structured", response_model=s.StructuredResponse, response_model_exclude_unset=True)
async def structured_search(payload: s.StructuredRequest, request: Request):
    return await invoke(request, "structured_search", payload)


@router.post("/parse-query", response_model=s.ParseResponse, response_model_exclude_unset=True)
async def parse_query(payload: s.QueryRequest, request: Request):
    return await invoke(request, "parse", payload)


@router.post("/extract-entities", response_model=s.EntitiesResponse)
async def entities(payload: s.TextRequest, request: Request):
    return await invoke(request, "extract_entities", payload)


@router.post("/extract-signals", response_model=s.SignalsResponse)
async def signals(payload: s.SignalsRequest, request: Request):
    return await invoke(request, "extract_signals", payload)


@router.post("/classify-intent", response_model=s.IntentResponse)
async def intent(payload: s.QueryRequest, request: Request):
    return await invoke(request, "classify", payload)


@router.post("/summarize", response_model=s.SummaryResponse, response_model_exclude_unset=True,
             description="Hybrid/extractive evidence is source-supported, not human-verified. Lead2 is an unfiltered baseline.")
async def summarize(payload: s.SummaryRequest, request: Request):
    return await invoke(request, "summarize", payload)


@router.post("/check-compliance", response_model=s.ComplianceResponse,
             description="Frozen v1.2 language screening. A ready result is not legal certification. Offsets are Unicode code points with exclusive end.")
async def compliance(payload: s.TextRequest, request: Request):
    return await invoke(request, "check_compliance", payload)


@router.get("/health", response_model=s.HealthResponse)
async def health():
    return dict(status="ok", version=VERSION)


@router.get("/ready", response_model=s.ReadyResponse, responses={503: {"model": s.ReadyResponse}})
async def ready(request: Request, response: Response):
    result = await invoke(request, "readiness")
    response.status_code = 200 if result["status"] == "ready" else 503
    return result
