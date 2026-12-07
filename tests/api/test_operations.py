from concurrent.futures import ThreadPoolExecutor
import json
import logging
from threading import Event

import pytest
from fastapi.testclient import TestClient

from api.config import Settings
from api.operations import LOGGER
from api import schemas as s
from test_cache_controls import Clock


@pytest.fixture
def logs():
    records=[]
    class Capture(logging.Handler):
        def emit(self, record):
            records.append(record.getMessage())
    handler=Capture();LOGGER.addHandler(handler)
    yield records
    LOGGER.removeHandler(handler)


def test_structured_log_fields_cache_and_request_ids(client,logs):
    body={'text':'Sunny patio.'}
    first=client.post('/check-compliance',json=body)
    second=client.post('/check-compliance',json=body)
    rows=[json.loads(x) for x in logs]
    assert [x['cache'] for x in rows]==['MISS','HIT']
    for row,response in zip(rows,[first,second]):
        assert set(row)=={'request_id','method','route','status','duration_ms','cache','error_code'}
        assert row['request_id']==response.headers['x-request-id']
        assert row['route']=='/check-compliance'
        assert row['status']==200 and row['error_code'] is None and row['duration_ms']>=0
    assert rows[0]['request_id']!=rows[1]['request_id']


def test_sensitive_sentinels_absent_from_logs_and_errors(client,logs,monkeypatch):
    secret='PRIVATE-SENTINEL-password=hidden'
    headers={'authorization':secret,'cookie':secret,'x-request-id':secret,'x-forwarded-for':secret}
    successful=client.post('/extract-entities?token='+secret,json={'text':secret+' 3 bedrooms'},headers=headers)
    assert successful.status_code==200
    bad=client.post('/search',json={'query':'home',secret:secret},headers=headers)
    unknown=client.get('/'+secret+'?q='+secret)
    malformed=client.post('/search',content='{"query":'+secret,headers={'content-type':'application/json'})
    def fail(request):
        raise RuntimeError(secret)
    monkeypatch.setattr(client.app.state.services,'classify',fail)
    internal=client.post('/classify-intent',json={'query':secret})
    for response in [bad,unknown,malformed,internal]:
        assert response.status_code>=400 and secret not in response.text
    assert secret not in '\n'.join(logs)
    rows=[json.loads(x) for x in logs]
    assert rows[2]['route']=='<unmatched>'
    assert rows[-1]['error_code']=='INTERNAL_ERROR'


def test_database_exception_and_parameters_not_logged(make_client,logs):
    def execute(sql,params):
        raise RuntimeError('SQL-PRIVATE password=SECRET')
    c=make_client(executor=execute)
    response=c.post('/search/structured',json={'query':'Find homes in San Diego under $800k'})
    assert response.status_code==503
    rendered='\n'.join(logs)
    assert all(value not in rendered for value in ['SQL-PRIVATE','SECRET','San Diego','800000','SELECT'])
    assert json.loads(logs[-1])['error_code']=='DATABASE_EXECUTION_FAILED'


def test_body_limit_streams_and_dishonest_length(client,logs):
    response=client.post('/search',content=iter([b'a'*150000,b'b'*150000]),
                         headers={'content-length':'1','content-type':'application/json'})
    assert response.status_code==413 and response.headers['x-cache']=='BYPASS'
    assert json.loads(logs[-1])['error_code']=='BODY_TOO_LARGE'
    response=client.post('/search',content=b'{broken',headers={'content-type':'application/json'})
    assert response.status_code==422
    assert json.loads(logs[-1])['error_code']=='INVALID_REQUEST'


def test_overload_is_immediate_and_probes_and_cache_stay_responsive(make_client,monkeypatch):
    c=make_client(settings=Settings(inference_concurrency=1),probe=lambda:True,executor=lambda sql,params:[])
    assert c.post('/check-compliance',json={'text':'Sunny patio.'}).status_code==200
    service=c.app.state.services; original=service.classify
    entered,release=Event(),Event()
    def blocking(request):
        entered.set();assert release.wait(5)
        return original(request)
    monkeypatch.setattr(service,'classify',blocking)
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending=pool.submit(c.post,'/classify-intent',json={'query':'Browse homes'})
        try:
            assert entered.wait(3)
            overloaded=pool.submit(c.post,'/classify-intent',json={'query':'Different query'}).result(timeout=2)
            assert overloaded.status_code==503 and overloaded.json()['error']['code']=='INFERENCE_BUSY'
            assert overloaded.headers['retry-after']=='1'
            assert c.get('/health').status_code==200
            assert c.get('/ready').status_code==200
            assert c.post('/check-compliance',json={'text':'Sunny patio.'}).headers['x-cache']=='HIT'
        finally:release.set()
        assert pending.result(timeout=3).status_code==200


def test_readiness_has_its_own_bounded_admission(make_client):
    entered,release=Event(),Event()
    def probe():
        entered.set();assert release.wait(5)
        return True
    c=make_client(executor=lambda sql,params:[],probe=probe)
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending=pool.submit(c.get,'/ready')
        try:
            assert entered.wait(3)
            busy=pool.submit(c.get,'/ready').result(timeout=2)
            assert busy.status_code==503 and busy.json()['error']['code']=='READINESS_BUSY'
            assert c.get('/health').status_code==200
            assert c.post('/classify-intent',json={'query':'Browse homes'}).status_code==200
        finally:release.set()
        assert pending.result(timeout=3).status_code==200


def test_http_concurrent_admission_and_independent_ips(client,monkeypatch):
    monkeypatch.setattr(client.app.state.rate_limiter,'clock',Clock())
    with ThreadPoolExecutor(max_workers=12) as pool:
        responses=list(pool.map(lambda _:client.get('/health'),range(20)))
    assert sum(r.status_code==200 for r in responses)==10
    assert sum(r.status_code==429 for r in responses)==10
    # Reuse the existing lifespan with a different socket peer, not a forwarding header.
    other=TestClient(client.app,client=('198.51.100.8',9000))
    try:
        assert other.get('/health').status_code==200
    finally:
        other.close()


def test_explicit_trusted_proxy_http_behavior(make_client,monkeypatch):
    c=make_client(settings=Settings(trusted_proxies=('10.0.0.0/8',)),client_ip='10.0.0.1')
    monkeypatch.setattr(c.app.state.rate_limiter,'clock',Clock())
    for _ in range(10):assert c.get('/health',headers={'x-forwarded-for':'203.0.113.1'}).status_code==200
    assert c.get('/health',headers={'x-forwarded-for':'203.0.113.1'}).status_code==429
    assert c.get('/health',headers={'x-forwarded-for':'203.0.113.2'}).status_code==200


def test_documentation_examples_validate_and_operational_headers(client):
    schema=client.get('/openapi.json').json()
    models={'/search':s.SearchResponse,'/search/structured':s.StructuredResponse,'/parse-query':s.ParseResponse,
        '/extract-entities':s.EntitiesResponse,'/extract-signals':s.SignalsResponse,'/classify-intent':s.IntentResponse,
        '/summarize':s.SummaryResponse,'/check-compliance':s.ComplianceResponse,'/health':s.HealthResponse,'/ready':s.ReadyResponse}
    for path,model in models.items():
        verb='get' if path in ['/health','/ready'] else 'post'
        operation=schema['paths'][path][verb]
        model.model_validate(operation['responses']['200']['content']['application/json']['examples']['success']['value'])
        assert len(operation['description'])>80
        assert 'Retry-After' in operation['responses']['429']['headers']
        assert 'X-Cache' in operation['responses']['200']['headers']
        if verb=='post':assert operation['requestBody']['content']['application/json']['examples']
    assert schema['x-model-artifacts']['compliance_rules']=='1.2'
    assert schema['x-model-artifacts']['runtime']['minilm_revision']


def test_cancellation_does_not_release_running_native_slot():
    import asyncio
    import anyio
    from api.errors import APIError
    from api.operations import WorkGate

    async def scenario():
        gate=WorkGate(1)
        entered,release,finished=Event(),Event(),Event()
        def native_work():
            entered.set()
            try:assert release.wait(5)
            finally:finished.set()
        task=asyncio.create_task(gate.run(native_work))
        try:
            with anyio.fail_after(3):
                while not entered.is_set():await anyio.sleep(.001)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):await task
            with pytest.raises(APIError,match='INFERENCE_BUSY'):
                await gate.run(lambda:None)
        finally:release.set()
        with anyio.fail_after(3):
            while not finished.is_set():await anyio.sleep(.001)
        assert await gate.run(lambda:'recovered')=='recovered'
    anyio.run(scenario)
