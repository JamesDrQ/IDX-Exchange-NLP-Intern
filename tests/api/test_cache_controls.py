from concurrent.futures import ThreadPoolExecutor
import json
from unittest.mock import Mock

from api.cache import ResponseCache, cache_key
from api.config import Settings


class Clock:
    def __init__(self):
        self.now = 0.0
    def __call__(self):
        return self.now


def test_fixed_ttl_not_extended_by_hits():
    clock=Clock(); cache=ResponseCache(ttl=10,clock=clock)
    assert cache.put('a',b'123')
    clock.now=9; assert cache.get('a')==b'123'
    clock.now=10; assert cache.get('a') is None
    assert cache.stats()=={'entries':0,'payload_bytes':0}


def test_lru_byte_entry_bounds_and_replacement():
    cache=ResponseCache(max_entries=2,max_bytes=6,max_entry_bytes=4)
    cache.put('a',b'aaa');cache.put('b',b'bbb');cache.get('a')
    cache.put('c',b'cc')
    assert cache.get('b') is None and cache.get('a')==b'aaa'
    assert cache.stats()=={'entries':2,'payload_bytes':5}
    cache.put('c',b'cccc')  # byte budget evicts a even though entry bound permits it
    assert cache.get('a') is None
    assert cache.stats()=={'entries':1,'payload_bytes':4}
    assert not cache.put('big',b'12345')
    assert cache.get('big') is None
    assert not cache.put('c',b'12345')
    assert cache.stats()['payload_bytes']==0


def test_key_isolation_exact_text_options_and_versions():
    a=cache_key('/extract-entities',{'text':'🏡 home','option':2},'v1')
    assert a==cache_key('/extract-entities',{'option':2,'text':'🏡 home'},'v1')
    assert len(a)==64 and 'home' not in a
    for endpoint,body,version in [('/check-compliance',{'text':'🏡 home','option':2},'v1'),
            ('/extract-entities',{'text':' 🏡 home','option':2},'v1'),
            ('/extract-entities',{'text':'🏡 home','option':3},'v1'),
            ('/extract-entities',{'text':'🏡 home','option':2},'v2')]:
        assert cache_key(endpoint,body,version)!=a


def test_concurrent_access_and_mutation_protection():
    cache=ResponseCache(max_entries=16,max_bytes=4096,max_entry_bytes=1024)
    def work(i):
        body=json.dumps({'value':[i]}).encode()
        key=str(i%16);cache.put(key,body)
        value=cache.get(key)
        if value is not None:
            decoded=json.loads(value);decoded['value'].append('mutation')
        assert cache.stats()['entries']<=16 and cache.stats()['payload_bytes']<=4096
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(work,range(300)))
    assert all(b'mutation' not in cache.get(str(i)) for i in range(16))


def test_http_cache_hits_ids_defaults_and_mutation(client,monkeypatch):
    service=client.app.state.services
    original=service.classify;spy=Mock(wraps=original)
    monkeypatch.setattr(service,'classify',spy)
    body={'query':'I want to schedule a tour this weekend'}
    first=client.post('/classify-intent',json=body)
    mutated=first.json();mutated['intent']='mutation'
    second=client.post('/classify-intent',json=body)
    assert first.headers['x-cache']=='MISS' and second.headers['x-cache']=='HIT'
    assert first.json()==second.json()
    assert first.headers['x-request-id']!=second.headers['x-request-id']
    spy.assert_called_once()
    a=client.post('/search',json={'query':'home with a pool'})
    b=client.post('/search',json={'query':'home with a pool','top_k':5,'method':'semantic'})
    assert a.headers['x-cache']=='MISS' and b.headers['x-cache']=='HIT'


def test_http_expiration_and_artifact_invalidation(client,monkeypatch):
    clock=Clock();monkeypatch.setattr(client.app.state.cache,'clock',clock)
    body={'text':'🏡 No children. Sunny patio.'}
    assert client.post('/check-compliance',json=body).headers['x-cache']=='MISS'
    assert client.post('/check-compliance',json=body).headers['x-cache']=='HIT'
    clock.now=300
    assert client.post('/check-compliance',json=body).headers['x-cache']=='MISS'
    monkeypatch.setattr(client.app.state,'cache_version','new-rule-or-artifact-fingerprint')
    assert client.post('/check-compliance',json=body).headers['x-cache']=='MISS'
    assert client.post('/check-compliance',json={'text':' '+body['text']}).headers['x-cache']=='MISS'


def test_errors_and_operational_routes_never_cached(client,monkeypatch):
    spy=Mock(side_effect=RuntimeError('SECRET exception'))
    monkeypatch.setattr(client.app.state.services,'classify',spy)
    for _ in range(2):
        response=client.post('/classify-intent',json={'query':'failure'})
        assert response.status_code==500 and response.headers['x-cache']=='BYPASS'
    assert spy.call_count==2
    assert client.app.state.cache.stats()['entries']==0
    for path in ['/health','/ready','/openapi.json']:
        assert client.get(path).headers['x-cache']=='BYPASS'


def test_database_results_always_bypass(make_client,database_rows):
    executor=Mock(return_value=database_rows)
    c=make_client(executor=executor,probe=lambda:True)
    for _ in range(2):
        response=c.post('/search/structured',json={'query':'Find homes in San Diego'})
        assert response.status_code==200 and response.headers['x-cache']=='BYPASS'
    assert executor.call_count==2
    assert c.app.state.cache.stats()['entries']==0


def test_oversized_and_disabled_response_cache(make_client):
    for config in [Settings(cache_enabled=False),Settings(cache_max_entry_bytes=1)]:
        c=make_client(settings=config)
        for _ in range(2):
            response=c.post('/extract-entities',json={'text':'A 3 bedroom home.'})
            assert response.status_code==200 and response.headers['x-cache']=='BYPASS'
        assert c.app.state.cache.stats()['entries']==0
