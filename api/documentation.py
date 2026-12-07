"""OpenAPI examples and operational contracts; no inference during docs requests."""
import json
from pathlib import Path

from fastapi.openapi.utils import get_openapi

from api.services import MANIFEST

DETAILS = {
    "/search": ("Rank the frozen listing corpus", "Semantic MiniLM/FAISS or BM25 ranking over 1,000 text records. Does not enforce structured price, city, or bedroom filters. top_k is 1–100; default 5. Semantic scores are cosine similarity; BM25 scores are not comparable probabilities."),
    "/search/structured": ("Retrieve supported listings from MySQL", "Preserves Week 8 parsing, answerability, parameterized SQL, strict bounds, post-query evidence checks, and summaries. No semantic fallback. Unsupported constraints and no results are completed domain responses (200). Database/inference failures are 503/500. Always bypasses the response cache."),
    "/parse-query": ("Parse filters and assess query coverage", "Returns original and normalized query, filters, validation issues, and pre-query answerability. Supports one city, price, bedrooms, bathrooms, and private-pool preference within the existing grammar. No database execution. Unknown constraints are not silently enforced."),
    "/extract-entities": ("Extract exact entity spans and values", "BEDROOM, BATHROOM, SQFT, PRICE, and AMENITY spans use the original, untrimmed text. Offsets are zero-based Unicode code points, with exclusive end; they are not UTF-8 bytes or JavaScript UTF-16 units."),
    "/extract-signals": ("Extract listing facts, flags, and keywords", "Accepts only documented RETS source fields. Nullable flags preserve unknown versus false. Existing Week 6 precedence is unchanged; bedroom/bathroom/sqft extraction still uses remarks. Unknown bounded flag strings retain unknown semantics."),
    "/classify-intent": ("Classify query intent", "Frozen word/character TF-IDF Hybrid classifier: browsing, researching, or high_intent_inquiry. The low-confidence threshold remains 0.60. Confidence is a heuristic, not a calibrated guarantee of buyer readiness."),
    "/summarize": ("Summarize supplied listing evidence", "Methods: hybrid (default), extractive, or lead2. Requested sentence budget is 2 or 3; lead2 only accepts 2 and remains an unfiltered baseline. Returns supported evidence/conflicts and Hybrid evidence. Empty evidence may yield an empty summary. Source-supported does not mean human-verified."),
    "/check-compliance": ("Screen listing language with frozen v1.2 rules", "Preserves categories, severities, review/publication flags, and exact original-text findings. Unicode code-point offsets have exclusive end. No custom regex or client approval override. Ready means no blocking pattern detected, not legal certification; known false negatives remain."),
    "/health": ("Check process liveness", "No request body or parameters. Does not run inference or check MySQL. Remains responsive when inference capacity is full, subject to the same per-IP admission limit."),
    "/ready": ("Inspect required and optional capabilities", "No request body or parameters. Checks model availability and separately probes database schema/access when enabled. Database is disabled/optional by default: HTTP 200 may include database.ready=false. API_REQUIRE_DATABASE=true makes database failure return 503. Uses a separate bounded worker so inference saturation does not queue readiness behind inference."),
}

ERROR_EXAMPLES = {
    "400": ("HTTP_ERROR", "Malformed request"),
    "404": ("HTTP_ERROR", "Route not found"),
    "405": ("HTTP_ERROR", "Method not allowed"),
    "413": ("BODY_TOO_LARGE", "Request body exceeds the configured limit"),
    "422": ("INVALID_REQUEST", "Request validation failed"),
    "429": ("RATE_LIMITED", "Request admission is temporarily limited"),
    "500": ("INTERNAL_ERROR", "The operation could not be completed"),
    "503": ("DEPENDENCY_UNAVAILABLE", "A required NLP capability is unavailable"),
}


def configure_openapi(app):
    def openapi():
        if app.openapi_schema is not None:
            return app.openapi_schema
        schema = get_openapi(title=app.title, version=app.version, routes=app.routes,
            description=app.description + "\n\nQueries are limited to 2,000 characters; listing text to 20,000; "
            "bodies to 256 KiB by default, including streamed bodies. Unknown fields and invalid numeric types are rejected. "
            "All requests, including cache hits, docs, and probes, count toward 10 admitted requests per IP per rolling second. "
            "429 includes Retry-After (integer seconds). Exhausted IP tracking or inference capacity returns 503. "
            "X-Request-ID is generated for every request. X-Cache is HIT, MISS, or BYPASS. "
            "Successful deterministic NLP responses use a 300-second TTL/LRU cache (1,024 entries, 32 MiB payloads, 1 MiB per entry). "
            "Errors, structured searches, and health/readiness bypass caching. Cache TTL and bounds are configurable. "
            "Cache and rate limits are process-local, reset on restart, and do not coordinate across workers/replicas. "
            "Use one worker; disable server proxy rewriting; forwarding headers are ignored unless the socket peer is explicitly trusted. "
            "Models are loaded offline once. Frozen evaluations have limited/partly synthetic provenance: entity and signal extraction "
            "have documented misses, Hybrid summarization held-out ROUGE-L was 0.3689 (below 0.4), and compliance v1.2 "
            "missed seven positives in its 53-case synthetic fresh set. These are not guarantees of real-world accuracy.")
        examples = json.loads(Path(__file__).with_name("examples.json").read_text())
        for path, item in schema["paths"].items():
            verb = "get" if path in {"/health", "/ready"} else "post"
            operation = item[verb]
            operation["summary"], operation["description"] = DETAILS[path]
            operation["tags"] = ["Operations" if verb == "get" else "NLP"]
            if verb == "post":
                operation["requestBody"]["content"]["application/json"]["examples"] = {
                    "synthetic": {"summary": "Synthetic input", "value": examples[path]["request"]}}
            operation["responses"]["200"]["content"]["application/json"]["examples"] = {
                "success": {"summary": "Synthetic example; retrieval scores are illustrative", "value": examples[path]["response"]}}
            for code, response in operation["responses"].items():
                headers = response.setdefault("headers", {})
                headers["X-Request-ID"] = {"description": "Server-generated request ID; never cached", "schema": {"type": "string"}}
                headers["X-Cache"] = {"description": "HIT: cached payload; MISS: computed and stored; BYPASS: excluded, disabled, error, or oversized", "schema": {"type": "string", "enum": ["HIT", "MISS", "BYPASS"]}}
                if code in {"429", "503"}:
                    headers["Retry-After"] = {"description": "Integer delay in seconds; supplied for rate/capacity overload", "schema": {"type": "integer", "minimum": 1}}
                if code in ERROR_EXAMPLES:
                    error_code, message = ERROR_EXAMPLES[code]
                    response["description"] = message + ("; may also report capacity exhaustion" if code == "503" else "")
                    response["content"]["application/json"]["examples"] = {"error": {"value": {
                        "error": {"code": error_code, "message": message, "request_id": "0123456789abcdef0123456789abcdef", "details": []}}}}
            if path == "/ready":
                content = operation["responses"]["503"]["content"]["application/json"]
                content["schema"] = {"oneOf": [{"$ref": "#/components/schemas/ReadyResponse"}, {"$ref": "#/components/schemas/ErrorResponse"}]}
                content["examples"]["not_ready"] = {"value": {"status": "not_ready", "capabilities": {},
                    "database": {"ready": False, "required": True, "reason_code": "DATABASE_UNAVAILABLE", "mode": "mysql"}}}
        schema["x-model-artifacts"] = {"runtime": MANIFEST, "compliance_rules": "1.2", "intent_threshold": 0.60}
        app.openapi_schema = schema
        return schema
    app.openapi = openapi
