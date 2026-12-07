from dataclasses import asdict

import pytest

from api import schemas as s


CASES = [
    ("/search", {"query": "modern home with a swimming pool", "top_k": 2}, s.SearchResponse),
    ("/search/structured", {"query": "Find 3-bedroom homes in San Diego under $800k"}, s.StructuredResponse),
    ("/parse-query", {"query": "Find 3-bedroom homes in Irvine under $800k"}, s.ParseResponse),
    ("/extract-entities", {"text": "A 3 bedroom home with 2 bathrooms and a covered patio."}, s.EntitiesResponse),
    ("/extract-signals", {"listing": {"L_Remarks": "A 3 bedroom home with a private pool."}}, s.SignalsResponse),
    ("/classify-intent", {"query": "I want to schedule a tour this weekend"}, s.IntentResponse),
    ("/summarize", {"remarks": "A 3 bedroom home has 2 bathrooms. Enjoy a covered patio."}, s.SummaryResponse),
    ("/check-compliance", {"text": "No children. Sunny patio."}, s.ComplianceResponse),
]


@pytest.mark.parametrize("path,payload,model", CASES)
def test_real_endpoint_contracts(client, path, payload, model):
    response = client.post(path, json=payload)
    assert response.status_code == 200, response.text
    model.model_validate(response.json())
    assert len(response.headers["x-request-id"]) == 32


def test_health_ready_and_real_initialization(client):
    assert client.get("/health").json()["status"] == "ok"
    response = client.get("/ready")
    assert response.status_code == 200, response.text
    data = s.ReadyResponse.model_validate(response.json())
    assert all(item.ready for item in data.capabilities.values())
    assert data.database.mode == "injected"  # Explicitly NOT live MySQL.


@pytest.mark.parametrize("method", ["semantic", "bm25"])
def test_real_retrieval_parity(client, method):
    from scripts.compare_week5_search import bm25_search
    payload = {"query": "modern home with a swimming pool", "top_k": 3, "method": method}
    service = client.app.state.services
    if method == "semantic":
        expected = service.require("semantic").search(payload["query"], 3)
    else:
        df, index = service.require("bm25")
        expected = bm25_search(df, index, payload["query"], 3)
    data = client.post("/search", json=payload).json()
    assert data["results"] == expected
    assert data["corpus_size"] == 1000
    assert data["structured_filters_enforced"] is False
    assert len(data["corpus_version"]) == 64


def test_parser_and_classifier_parity(client):
    from scripts.answerability_checker import normalize_query
    query = "Find 3-bedroom homes in Irvine under $800k"
    service = client.app.state.services
    expected = asdict(service.require("parser").parse(normalize_query(query)))
    response = client.post("/parse-query", json={"query": query}).json()
    assert response["filters"] == expected
    assert response["answerability"]["strict_price_bounds"] == ["price_max"]
    query = "I want to schedule a tour this weekend"
    response = client.post("/classify-intent", json={"query": query}).json()
    assert response == service.require("intent").classifier.predict(query)
    assert response["low_confidence"] == (response["confidence"] < 0.60)


@pytest.mark.parametrize("text", ["🏡 Café: 3 bedrooms and 2 bathrooms. Private pool.",
                                  "  Two bedrooms, a covered patio, and French doors.  "])
def test_entity_parity_and_exact_unicode_offsets(client, text):
    extractor = client.app.state.services.require("entities")
    data = client.post("/extract-entities", json={"text": text}).json()
    assert [[x["start"], x["end"], x["label"]] for x in data["spans"]] == extractor.extract_spans(text)
    assert data["values"] == extractor.extract_all(text)
    for span in data["spans"]:
        assert text[span["start"]:span["end"]] == span["text"]


def test_signal_parity_nullable_and_source_fields(client):
    listing = {"L_ListingID": "0001", "L_Remarks": "No pool. A 3 bedroom home.",
               "L_SystemPrice": 750000, "PoolPrivateYN": None}
    expected = client.app.state.services.require("signals").extract_signals(listing)
    assert client.post("/extract-signals", json={"listing": listing}).json() == expected
    data = client.post("/extract-signals", json={"listing": {}}).json()
    assert data["flags"]["pool"] is None
    assert data["entities"]["bedrooms"] is None


@pytest.mark.parametrize("flag", ["yes", " FALSE ", "unknown", None, 0, 1])
def test_database_flag_formats_preserve_existing_semantics(client, flag):
    listing={"GarageYN":flag}
    expected=client.app.state.services.require("signals").extract_signals(listing)
    assert client.post("/extract-signals",json={"listing":listing}).json()==expected


@pytest.mark.parametrize("method", ["hybrid", "extractive", "lead2"])
@pytest.mark.parametrize("sentences", [2, 3])
def test_summary_parity(client, method, sentences):
    text = "This 3 bedroom home has 2 bathrooms. Enjoy a covered patio and private pool. A renovated kitchen offers storage."
    fields = {"L_City": "Irvine", "L_SystemPrice": 750000, "PoolPrivateYN": "1"}
    response = client.post("/summarize", json={"remarks": text, "source_fields": fields,
                                             "method": method, "num_sentences": sentences})
    if method == "lead2" and sentences == 3:
        assert response.status_code == 422
        return
    summarizer = client.app.state.services.require("summarizer")
    evidence = summarizer.supported_evidence(text, fields)
    if method == "hybrid":
        expected = summarizer.hybrid_summary(text, fields, sentences)
    elif method == "extractive":
        expected = summarizer.extractive_summary(text, {k:v["value"] for k,v in evidence["fields"].items()}, sentences)
    else:
        expected = summarizer.lead2_summary(text)
    assert response.status_code == 200, response.text
    assert response.json()["summary"] == expected
    assert response.json()["supported_evidence"] == evidence
    if method == "hybrid":
        assert response.json()["hybrid_evidence"] == summarizer.hybrid_evidence(text, fields)


@pytest.mark.parametrize("text", ["🏡 No children. Sunny patio.", "  No children — 55+ community.  ",
    "Wheelchair accessible entrance.", "White cabinets and French doors.",
    "The rule that tenants must attend church has been abolished."])
def test_compliance_rule_parity_and_offsets(client, text):
    expected = client.app.state.services.require("compliance").check_listing(text)
    data = client.post("/check-compliance", json={"text": text}).json()
    assert data.pop("rule_version") == "1.2"
    assert data == expected
    for finding in data["findings"]:
        assert finding["matched_text"] == text[finding["start"]:finding["end"]]


def test_openapi_and_swagger(client):
    response = client.get("/openapi.json")
    assert response.status_code == 200
    data = response.json()
    assert set(data["paths"]) == {path for path, _, _ in CASES} | {"/health", "/ready"}
    for path, _, _ in CASES:
        operation = data["paths"][path]["post"]
        assert "$ref" in operation["requestBody"]["content"]["application/json"]["schema"]
        assert "422" in operation["responses"] and "503" in operation["responses"]
    assert client.get("/docs").status_code == 200
    assert client.get("/redoc").status_code == 200
