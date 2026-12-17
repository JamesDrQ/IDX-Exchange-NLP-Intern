"""Opt-in real HTTP/UI integration against a running database-disabled API."""
import os
import time

import pytest
from streamlit.testing.v1 import AppTest

from ui.client import APIClient, api_url
from ui.workflows import MODES

pytestmark = pytest.mark.skipif(os.environ.get("IDX_UI_LIVE_TESTS") != "1",
    reason="Start the local API and set IDX_UI_LIVE_TESTS=1 for real HTTP integration")


def test_real_api_product_journey():
    time.sleep(1.1)  # Respect the existing shared per-IP rolling window.
    at = AppTest.from_file("streamlit_app.py", default_timeout=45).run()
    assert not at.exception
    assert at.session_state.service_status["ready"]["database"]["mode"] == "disabled"
    at.button(key="FormSubmitter:search_form-Search").click().run()
    assert not at.exception
    bundle = at.session_state.search_bundle
    for method in ("semantic", "bm25"):
        assert bundle[method]["data"]["corpus_size"] == 1000
        assert bundle[method]["data"]["structured_filters_enforced"] is False
        assert len(bundle[method]["data"]["results"]) == 5
    time.sleep(1.1)
    at.button(key="inspect_semantic_0").click().run()
    assert not at.exception
    analysis = at.session_state.selected_listing["analysis"]
    assert all("data" in result for result in analysis.values())
    assert analysis["summary"]["data"]["summary_available"]
    at.radio(key="feedback_1").set_value("Useful").run()
    at.radio(key="page").set_value("Listing studio").run()
    at.text_area(key="remarks").set_value("A 3 bedroom home has 2 bathrooms. Enjoy a covered patio. No children.")
    time.sleep(1.1)
    at.button(key="FormSubmitter:studio_form-Analyze listing").click().run()
    assert not at.exception
    results = at.session_state.studio_result["results"]
    assert results["compliance"]["data"]["status"] == "blocked"
    assert results["entities"]["data"]["values"]["bedrooms"] == 3
    at.radio(key="page").set_value("Session metrics").run()
    assert not at.exception
    assert next(m.value for m in at.metric if m.label == "Failed API calls") == "0"
    assert next(m.value for m in at.metric if m.label == "Useful feedback") == "100%"
    at.radio(key="page").set_value("Search & compare").run()
    assert at.radio(key="feedback_1").value == "Useful"
    at.selectbox(key="mode").set_value(MODES[3])
    at.text_input(key="query").set_value("Find 3-bedroom homes in Irvine under $800k")
    time.sleep(1.1)
    at.button(key="FormSubmitter:search_form-Search").click().run()
    assert not at.exception
    assert at.session_state.search_bundle["structured"]["code"] == "DATABASE_UNAVAILABLE"
    assert not any(row["endpoint"] == "/search/structured" for row in at.session_state.requests)


def test_real_client_cache_and_unknown_keywords():
    time.sleep(1.1)
    with APIClient(api_url()) as client:
        payload = {"query": "zxqvtrnplkweekeleven", "method": "bm25", "top_k": 3}
        first = client.request("/search", payload)
        second = client.request("/search", payload)
        assert first.cache in {"MISS", "HIT"} and second.cache == "HIT"
        assert first.data == second.data
        from ui.workflows import visible_hits
        assert visible_hits(second.data) == []
