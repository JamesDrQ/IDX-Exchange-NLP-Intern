from copy import deepcopy

import pytest

from ui.client import APIProblem, Reply


@pytest.fixture
def fake_api(monkeypatch):
    """Explicit synthetic UI fixtures, never used by the running product."""
    from ui import app
    state = {"calls": [], "fail": {}, "database": False, "hits": True, "zero": False,
             "structured_status": "answerable"}
    evidence = {"fields": {}, "features": [], "conflicting_fields": [], "conflicting_features": [],
                "human_verified": False, "status": "automatically_source_supported_not_human_verified"}
    class Fake:
        def __init__(self, base_url, observer=None):
            self.observer = observer
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def request(self, path, payload=None):
            state["calls"].append((path, payload))
            failure = state["fail"].get(path + ":" + (payload or {}).get("method", ""), state["fail"].get(path))
            if self.observer:
                self.observer({"endpoint": path, "status": 503 if failure else 200,
                    "elapsed_ms": 10, "ok": not failure, "cache": "MISS"})
            if failure:
                raise failure
            intent = {"intent": "browsing", "confidence": .8, "low_confidence": False}
            if path == "/health":
                data = {"status": "ok", "version": "test"}
            elif path == "/ready":
                data = {"status": "ready", "capabilities": {"semantic": {"ready": True},
                    "structured": {"ready": state["database"]}}, "database": {"ready": state["database"], "mode": "injected"}}
            elif path == "/parse-query":
                data = {"filters": {"bedrooms_min": 3, "price_max": 800000}, "validation_errors": [],
                        "answerability": {"answerable": True, "explanation": "Supported query."}}
            elif path == "/classify-intent":
                data = intent
            elif path == "/search":
                method = payload["method"]
                hit = {"listing_id": "synthetic-1", "remarks": "A 3 bedroom home. Enjoy a patio.",
                       "similarity": .6, "score": 0 if state["zero"] else 2}
                data = {"method": method, "corpus_size": 1000, "results": [hit] if state["hits"] else []}
            elif path == "/search/structured":
                status = state["structured_status"]
                data = {"answerable": status == "answerable", "explanation": "No matching listings." if status == "no_results" else "Unsupported constraint.",
                    "reason_code": status.upper(), "has_more": True, "result_limit": 20,
                    "results": [{"listing_id": "synthetic-structured", "summary": "A home in Irvine.", "summary_available": True,
                        "requested_fields": {"L_City": "Irvine"}, "supported_evidence": evidence}] if status == "answerable" else []}
            elif path == "/summarize":
                data = {"summary": "A home with a patio.", "summary_available": True,
                        "method": payload["method"], "supported_evidence": evidence}
            elif path == "/extract-entities":
                data = {"spans": [{"start": 2, "end": 11, "label": "BEDROOM", "text": "3 bedroom"}]}
            elif path == "/extract-signals":
                data = {"amenities": ["patio"], "flags": {"pool": None}, "property_condition": None}
            else:
                data = {"status": "blocked", "findings": [{"severity": "error", "category": "familial_status",
                    "matched_text": "No children", "explanation": "Resident restriction.", "recommended_action": "Remove the restriction."}]}
            return Reply(deepcopy(data), 10, "MISS", "test")
    monkeypatch.setattr(app, "APIClient", Fake)
    monkeypatch.delenv("IDX_API_BASE_URL", raising=False)
    return state
