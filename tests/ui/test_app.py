import pytest
from streamlit.testing.v1 import AppTest

from ui.client import APIProblem
from ui.workflows import MODES


def app():
    at = AppTest.from_file("streamlit_app.py", default_timeout=15).run()
    assert not at.exception
    return at


def submit(at):
    at.button(key="FormSubmitter:search_form-Search").click().run()
    assert not at.exception


def test_search_details_feedback_navigation_and_clear(fake_api):
    at = app()
    submit(at)
    assert len([b for b in at.button if b.label == "Summary & details"]) == 2
    assert any("not enforced" in item.value for item in at.info)
    before = len(fake_api["calls"])
    at.radio(key="feedback_1").set_value("Useful").run()
    assert len(fake_api["calls"]) == before
    at.button(key="inspect_semantic_0").click().run()
    assert not at.exception
    assert "Listing summary" in [s.value for s in at.subheader]
    assert any("discriminatory" in e.value for e in at.error)
    at.radio(key="page").set_value("Session metrics").run()
    assert next(m.value for m in at.metric if m.label == "Useful feedback") == "100%"
    at.radio(key="page").set_value("Search & compare").run()
    assert at.radio(key="feedback_1").value == "Useful"
    assert at.session_state.search_events[-1]["feedback"] == "Useful"
    next(b for b in at.button if b.label == "Clear session").click().run()
    assert not at.exception and "search_bundle" not in at.session_state
    assert "search_count" not in at.session_state


def test_disabled_database_never_runs_or_substitutes_search(fake_api):
    at = app()
    at.selectbox(key="mode").set_value(MODES[3])
    submit(at)
    assert not any(path in ("/search", "/search/structured") for path, _ in fake_api["calls"])
    assert any("MySQL" in w.value and "no listing search" in w.value for w in at.warning)
    assert not at.session_state.search_events[-1]["retrieval_completed"]


@pytest.mark.parametrize("status", ["answerable", "no_results", "unsupported"])
def test_structured_response_states(fake_api, status):
    fake_api.update(database=True, structured_status=status)
    at = app()
    at.selectbox(key="mode").set_value(MODES[3])
    submit(at)
    assert any(path == "/search/structured" for path, _ in fake_api["calls"])
    assert not any(path == "/search" for path, _ in fake_api["calls"])
    if status == "answerable":
        assert any("first 20" in item.value for item in at.info)
    else:
        assert not any(b.label == "Summary & details" for b in at.button)


def test_partial_failure_preserves_keyword_results_and_new_failure_clears_details(fake_api):
    at = app()
    submit(at)
    at.button(key="inspect_semantic_0").click().run()
    fake_api["fail"]["/parse-query"] = APIProblem("Parser unavailable")
    fake_api["fail"]["/search:semantic"] = APIProblem("Semantic model unavailable")
    submit(at)
    assert any(w.value == "Parser unavailable" for w in at.warning)
    assert "selected_listing" not in at.session_state
    assert len([b for b in at.button if b.label == "Summary & details"]) == 1
    assert any(w.value == "Semantic model unavailable" for w in at.warning)
    fake_api["fail"]["/search"] = APIProblem("Wait briefly", status=429, retry_after=2)
    submit(at)
    assert not any(b.label == "Summary & details" for b in at.button)
    assert any("2 seconds" in c.value for c in at.caption)


def test_empty_input_and_zero_keyword_results(fake_api):
    at = app()
    before = len(fake_api["calls"])
    at.text_input(key="query").set_value(" ")
    submit(at)
    assert len(fake_api["calls"]) == before
    assert "search_count" not in at.session_state
    fake_api["zero"] = True
    at.text_input(key="query").set_value("zzzzxq")
    at.selectbox(key="mode").set_value(MODES[2])
    submit(at)
    assert any("No positive keyword matches" in item.value for item in at.info)
    assert not any(b.label == "Summary & details" for b in at.button)


def test_empty_semantic_results(fake_api):
    fake_api["hits"] = False
    at = app()
    at.selectbox(key="mode").set_value(MODES[1])
    submit(at)
    assert any("No listings returned" in item.value for item in at.info)


def test_offline_backend_does_not_crash(fake_api):
    fake_api["fail"] = {path: APIProblem("Cannot reach the API") for path in ["/health", "/ready", "/search", "/parse-query", "/classify-intent"]}
    at = app()
    assert any(e.value == "API offline" for e in at.error)
    submit(at)
    assert any(w.value == "Cannot reach the API" for w in at.warning)


def test_studio_lead2_and_source_only_summary(fake_api):
    at = app()
    at.radio(key="page").set_value("Listing studio").run()
    at.selectbox(key="summary_method").set_value("lead2")
    at.selectbox(key="sentences").set_value(3)
    at.button(key="FormSubmitter:studio_form-Analyze listing").click().run()
    assert not at.exception
    payload = next(payload for path, payload in fake_api["calls"] if path == "/summarize")
    assert payload["num_sentences"] == 2
    fake_api["calls"].clear()
    at.text_area(key="remarks").set_value("")
    next(t for t in at.text_input if t.label == "Bedrooms").set_value("3")
    at.button(key="FormSubmitter:studio_form-Analyze listing").click().run()
    assert not at.exception
    assert [path for path, _ in fake_api["calls"]] == ["/summarize"]
    assert fake_api["calls"][0][1]["source_fields"] == {"BedroomsTotal": 3}


@pytest.mark.parametrize("value", ["-2", "nan", "inf", "abc"])
def test_studio_rejects_invalid_numbers_without_requests(fake_api, value):
    at = app()
    at.radio(key="page").set_value("Listing studio").run()
    next(t for t in at.text_input if t.label == "Price").set_value(value)
    before = len(fake_api["calls"])
    at.button(key="FormSubmitter:studio_form-Analyze listing").click().run()
    assert not at.exception and len(fake_api["calls"]) == before
    assert any("nonnegative" in w.value for w in at.warning)


def test_keyword_missing_scores_are_not_matches():
    from ui.workflows import visible_hits
    assert visible_hits({"method": "bm25", "results": [{"score": None}, {}, {"score": 0}, {"score": 2}]}) == [{"score": 2}]
