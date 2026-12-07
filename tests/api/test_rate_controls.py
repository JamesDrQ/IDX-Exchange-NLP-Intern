from concurrent.futures import ThreadPoolExecutor

import pytest

from api.config import Settings
from api.rate_limit import ClientIdentity, SlidingWindowLimiter
from test_cache_controls import Clock


def test_ten_admissions_and_rolling_recovery():
    clock=Clock();limiter=SlidingWindowLimiter(clock=clock)
    for i in range(10):
        clock.now=i*.09
        assert limiter.admit('a').allowed
    clock.now=.99
    rejected=limiter.admit('a')
    assert not rejected.allowed and rejected.code=='RATE_LIMITED' and rejected.retry_after==1
    clock.now=1.0
    assert limiter.admit('a').allowed  # only the first timestamp has expired
    assert not limiter.admit('a').allowed
    clock.now=1.09
    assert limiter.admit('a').allowed


def test_independent_ips_and_concurrent_atomic_admission():
    limiter=SlidingWindowLimiter(clock=Clock())
    with ThreadPoolExecutor(max_workers=16) as pool:
        decisions=list(pool.map(lambda _:limiter.admit('a'),range(100)))
    assert sum(x.allowed for x in decisions)==10
    assert all(limiter.admit('b').allowed for _ in range(10))
    assert limiter.stats()=={'ips':2,'timestamps':20}


def test_saturation_does_not_evict_active_buckets_and_idle_cleanup():
    clock=Clock();limiter=SlidingWindowLimiter(max_ips=2,idle_seconds=2,clock=clock)
    assert all(limiter.admit('a').allowed for _ in range(10))
    assert limiter.admit('b').allowed
    assert limiter.admit('c').code=='RATE_LIMIT_CAPACITY'
    assert limiter.admit('a').code=='RATE_LIMITED'
    clock.now=2
    assert limiter.admit('c').allowed
    assert limiter.stats()=={'ips':1,'timestamps':1}


def scope(peer,forwarded=None):
    return {'client':(peer,1234),'headers':[] if forwarded is None else [(b'x-forwarded-for',forwarded.encode())]}


def test_untrusted_forwarding_and_ipv4_mapped_identity():
    resolver=ClientIdentity()
    assert resolver.resolve(scope('203.0.113.1','198.51.100.5'))=='203.0.113.1'
    assert resolver.resolve(scope('::ffff:203.0.113.1'))=='203.0.113.1'
    assert resolver.resolve({'client':None})=='unknown'


def test_trusted_chain_stops_at_first_untrusted_address():
    resolver=ClientIdentity(('10.0.0.0/8','127.0.0.1'))
    assert resolver.resolve(scope('10.0.0.1','192.0.2.99, 203.0.113.5, 10.1.1.1'))=='203.0.113.5'
    assert resolver.resolve(scope('10.0.0.1','not-an-ip'))=='10.0.0.1'
    assert resolver.resolve(scope('10.0.0.1',','.join(['1.1.1.1']*33)))=='10.0.0.1'
    bad=scope('10.0.0.1','1.1.1.1');bad['headers']*=2
    assert resolver.resolve(bad)=='10.0.0.1'


def test_cached_requests_count_and_spoofed_headers_cannot_bypass(client,monkeypatch):
    monkeypatch.setattr(client.app.state.rate_limiter,'clock',Clock())
    responses=[client.post('/check-compliance',json={'text':'Sunny patio.'},
        headers={'x-forwarded-for':f'198.51.100.{i}','x-real-ip':f'198.51.100.{i}'}) for i in range(11)]
    assert all(r.status_code==200 for r in responses[:10])
    assert responses[0].headers['x-cache']=='MISS'
    assert all(r.headers['x-cache']=='HIT' for r in responses[1:10])
    assert responses[10].status_code==429 and int(responses[10].headers['retry-after'])>=1
    assert responses[10].headers['x-cache']=='BYPASS'


def test_http_admission_precedes_body_and_capacity_is_sanitized(client,monkeypatch):
    monkeypatch.setattr(client.app.state.rate_limiter,'clock',Clock())
    for _ in range(10):assert client.get('/health').status_code==200
    assert client.post('/search',content=b'x'*300000).status_code==429
    limiter=SlidingWindowLimiter(max_ips=1,clock=Clock())
    limiter.admit('another-ip')
    monkeypatch.setattr(client.app.state,'rate_limiter',limiter)
    response=client.get('/health')
    assert response.status_code==503 and response.json()['error']['code']=='RATE_LIMIT_CAPACITY'


@pytest.mark.parametrize('values',[{'trusted_proxies':('*',)},{'rate_idle_seconds':0},
    {'cache_ttl':0},{'cache_max_entries':0},{'cache_max_bytes':0}])
def test_invalid_control_config_rejected(values):
    with pytest.raises(ValueError):Settings(**values)
