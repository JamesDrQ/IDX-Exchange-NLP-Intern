"""Small product workflows with explicit partial failures and no model fallbacks."""
from time import perf_counter

from ui.client import APIProblem

MODES = ("Compare semantic + keyword", "Semantic search", "Keyword search", "Structured filters (MySQL)")
FILTER_NAMES = {"city": "City", "price_min": "Price minimum", "price_max": "Price maximum",
    "bedrooms_min": "Bedrooms minimum", "bedrooms_max": "Bedrooms maximum",
    "bathrooms_min": "Bathrooms minimum", "bathrooms_max": "Bathrooms maximum", "pool": "Pool"}


def structured_available(ready):
    return bool(ready and ready.get("database", {}).get("ready")
                and ready.get("capabilities", {}).get("structured", {}).get("ready"))


def attempt(client, path, payload):
    try:
        reply = client.request(path, payload)
        return {"data": reply.data, "elapsed_ms": reply.elapsed_ms, "cache": reply.cache}
    except APIProblem as exc:
        return {"error": str(exc), "code": exc.code, "retry_after": exc.retry_after}


def search(client, query, mode, top_k, ready):
    started = perf_counter()
    bundle = {"query": query, "mode": mode, "top_k": top_k}
    bundle["parse"] = attempt(client, "/parse-query", {"query": query})
    bundle["intent"] = attempt(client, "/classify-intent", {"query": query})
    if mode == MODES[3]:
        if structured_available(ready):
            bundle["structured"] = attempt(client, "/search/structured", {"query": query, "summary_method": "hybrid"})
        else:
            bundle["structured"] = {"error": "Structured search needs an available MySQL database. Query analysis is shown below; no listing search was run.", "code": "DATABASE_UNAVAILABLE"}
    else:
        methods = ["semantic", "bm25"] if mode == MODES[0] else ["semantic" if mode == MODES[1] else "bm25"]
        for method in methods:
            bundle[method] = attempt(client, "/search", {"query": query, "method": method, "top_k": top_k})
    bundle["elapsed_ms"] = (perf_counter() - started) * 1000
    return bundle


def visible_hits(data):
    """BM25 pads top-k with zero scores; those are not keyword matches."""
    hits = data.get("results", [])
    return [hit for hit in hits if (hit.get("score") or 0) > 0] if data.get("method") == "bm25" else hits


def listing_analysis(client, remarks, *, source_fields=None, method="hybrid", sentences=2):
    fields = source_fields or {}
    results = {"summary": attempt(client, "/summarize", {"remarks": remarks,
        "source_fields": fields, "method": method, "num_sentences": sentences})}
    if remarks.strip():
        results["entities"] = attempt(client, "/extract-entities", {"text": remarks})
        results["signals"] = attempt(client, "/extract-signals", {"listing": {**fields, "L_Remarks": remarks}})
        results["compliance"] = attempt(client, "/check-compliance", {"text": remarks})
    return results
