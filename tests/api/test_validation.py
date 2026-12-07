import pytest

from api.schemas import ErrorResponse
from test_contracts import CASES


@pytest.mark.parametrize("path,payload,model", CASES)
def test_extra_fields_and_missing_body(client, path, payload, model):
    for body in ({**payload, "private-secret-field": "secret-value"}, None, [], "bad"):
        response = client.post(path, json=body)
        assert response.status_code == 422
        ErrorResponse.model_validate(response.json())
        assert "private-secret-field" not in response.text and "secret-value" not in response.text


@pytest.mark.parametrize("path,key", [("/search", "query"), ("/parse-query", "query"),
    ("/classify-intent", "query"), ("/search/structured", "query"),
    ("/extract-entities", "text"), ("/check-compliance", "text")])
@pytest.mark.parametrize("value", ["", " \n\t", 123, True, None, "x" * 20001])
def test_invalid_text(client, path, key, value):
    assert client.post(path, json={key:value}).status_code == 422


@pytest.mark.parametrize("value", [0, -1, 101, True, 1.5, "5"])
def test_search_numeric_bounds(client, value):
    assert client.post("/search", json={"query":"home", "top_k":value}).status_code == 422


@pytest.mark.parametrize("body", [
    {"remarks":"text", "num_sentences":1}, {"remarks":"text", "num_sentences":4},
    {"remarks":"text", "num_sentences":True}, {"remarks":"text", "method":"llm"},
    {"remarks":"x"*20001}, {"source_fields":{"L_SystemPrice":-1}},
    {"source_fields":{"L_Keyword2":True}}, {"source_fields":{"L_SystemPrice":"123"}},
    {"source_fields":{"secret-field":"secret-value"}},
])
def test_summary_validation(client, body):
    response = client.post("/summarize",json=body)
    assert response.status_code == 422
    assert "secret-value" not in response.text


def test_json_body_limit_and_finite_numbers(client):
    response = client.post("/search", content='{"query": SECRET}',headers={"content-type":"application/json"})
    assert response.status_code == 422 and "SECRET" not in response.text
    response = client.post("/summarize", content='{"source_fields":{"L_SystemPrice":NaN}}',headers={"content-type":"application/json"})
    assert response.status_code in (400, 422)
    response = client.post("/search",content=b"x"*262145)
    assert response.status_code == 413
    assert response.headers["x-request-id"] == response.json()["error"]["request_id"]
    response = client.post("/search",content=iter([b"x"*150000,b"x"*150000]))
    assert response.status_code == 413


@pytest.mark.parametrize("path", ["/parse-query", "/search/structured"])
def test_overflowing_query_numbers_are_rejected(client, path):
    response=client.post(path,json={"query":"Find homes with " + "9"*400 + " bathrooms"})
    assert response.status_code==422


def test_404_405_and_ids_are_safe(client):
    for response in (client.get("/secret-path"),client.get("/search")):
        assert response.status_code in (404,405)
        assert "secret-path" not in response.text
        assert response.json()["error"]["request_id"] == response.headers["x-request-id"]
    a=client.get("/health",headers={"x-request-id":"attacker"})
    b=client.get("/health",headers={"x-request-id":"attacker"})
    assert a.headers["x-request-id"] != b.headers["x-request-id"]
