from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import Mock

import pytest

from api.config import Settings
from api.services import Services, verify_files


def test_optional_missing_database_preserves_nlp(make_client):
    c = make_client()
    ready = c.get("/ready")
    assert ready.status_code == 200
    assert ready.json()["database"] == {"ready":False,"required":False,
        "mode":"disabled","reason_code":"DATABASE_DISABLED"}
    assert ready.json()["capabilities"]["structured"]["ready"] is False
    assert c.post("/search/structured",json={"query":"Find homes"}).status_code == 503
    assert c.post("/check-compliance",json={"text":"Sunny patio."}).status_code == 200
    # Preserve pre-query rejection even when execution is unavailable.
    response = c.post("/search/structured",json={"query":"Find homes without a pool"})
    assert response.status_code == 200
    assert response.json()["execution_attempted"] is False


def test_required_database_readiness_without_credentials(make_client, monkeypatch):
    for prefix in ("IDX_MYSQL", "MYSQL", "DB"):
        for field in ("USER", "PASSWORD", "DATABASE", "NAME"):
            monkeypatch.delenv(f"{prefix}_{field}", raising=False)
    c = make_client(settings=Settings(database_enabled=True,database_required=True))
    response = c.get("/ready")
    assert response.status_code == 503
    assert response.json()["database"]["reason_code"] == "DATABASE_NOT_CONFIGURED"
    assert c.get("/health").status_code == 200
    assert c.post("/classify-intent",json={"query":"Browse homes"}).status_code == 200


def test_database_failures_and_unverified_probe_are_sanitized(make_client):
    def fail(*args):
        raise RuntimeError("password=SENSITIVE driver details")
    c = make_client(executor=fail, probe=fail)
    response = c.post("/search/structured",json={"query":"Find homes"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DATABASE_EXECUTION_FAILED"
    assert "SENSITIVE" not in response.text
    assert c.get("/ready").json()["database"]["ready"] is False
    c = make_client(executor=lambda sql,params: [])
    assert c.get("/ready").json()["database"]["reason_code"] == "DATABASE_UNVERIFIED"


@pytest.mark.parametrize("component,path,payload", [
    ("semantic","/search",{"query":"home"}),
    ("intent","/classify-intent",{"query":"home"}),
    ("summarizer","/summarize",{"remarks":"Sunny patio."}),
    ("compliance","/check-compliance",{"text":"Sunny patio."}),
    ("entities","/extract-entities",{"text":"3 bedrooms"}),
])
def test_missing_dependencies_are_explicit(make_client, component, path, payload):
    def unavailable():
        raise ModuleNotFoundError("sensitive/internal/path")
    c = make_client(overrides={component:unavailable})
    assert c.get("/ready").status_code == 503
    response = c.post(path,json=payload)
    assert response.status_code == 503
    assert "sensitive" not in response.text
    assert c.get("/health").status_code == 200


def test_init_once_and_shutdown_release(client):
    original = client.app.state.services
    factories = {name:Mock(return_value=obj) for name,obj in original.components.items()}
    service = Services(Settings(),factories=factories)
    service.initialize();service.initialize()
    for factory in factories.values():
        factory.assert_called_once()
    assert service.require("semantic") is original.require("semantic")
    service.close()
    assert service.components == {} and service.started is False


def test_corrupt_artifact_rejected_without_mutation(tmp_path, monkeypatch):
    import api.services as module
    name="data/models/week7_intent_classifier_hybrid.joblib"
    path=tmp_path/name;path.parent.mkdir(parents=True);path.write_bytes(b"not a model")
    monkeypatch.setattr(module,"ROOT",tmp_path)
    with pytest.raises(ValueError,match="integrity"):
        verify_files(name)
    assert path.read_bytes()==b"not a model"


def test_inference_does_not_block_event_loop(client, monkeypatch):
    entered, release = Event(), Event()
    service=client.app.state.services
    original=service.classify
    def waiting(request):
        entered.set()
        assert release.wait(5)
        return original(request)
    monkeypatch.setattr(service,"classify",waiting)
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending=pool.submit(client.post,"/classify-intent",json={"query":"Browse homes"})
        try:
            assert entered.wait(5)
            health=pool.submit(client.get,"/health")
            assert health.result(timeout=2).status_code==200
        finally:
            release.set()
        assert pending.result(timeout=5).status_code==200


def test_internal_and_response_errors_never_echo_input(client, monkeypatch):
    service=client.app.state.services
    def failure(request):
        raise RuntimeError("PRIVATE-REQUEST-CONTENT")
    monkeypatch.setattr(service,"classify",failure)
    response=client.post("/classify-intent",json={"query":"PRIVATE-REQUEST-CONTENT"})
    assert response.status_code==500 and "PRIVATE" not in response.text
    monkeypatch.setattr(service,"classify",lambda request:{"private":"PRIVATE-REQUEST-CONTENT"})
    response=client.post("/classify-intent",json={"query":"home"})
    assert response.status_code==500 and response.json()["error"]["code"]=="INVALID_RESPONSE"
    assert "PRIVATE" not in response.text


def test_concurrent_real_semantic_inference(client):
    def search(_):
        return client.post("/search",json={"query":"modern home with pool","top_k":2})
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses=list(pool.map(search,range(8)))
    assert all(r.status_code==200 for r in responses)
    assert all(r.json()==responses[0].json() for r in responses)
    assert len({r.headers["x-request-id"] for r in responses})==8


def test_config_validation(monkeypatch):
    with pytest.raises(ValueError):
        Settings(database_required=True)
    monkeypatch.setenv("API_RESULT_LIMIT","private-invalid-config")
    with pytest.raises(ValueError) as exc:
        Settings.from_env()
    assert "private-invalid-config" not in str(exc.value)
