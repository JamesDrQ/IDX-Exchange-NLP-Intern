import os
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from api.config import Settings
from api.main import create_app
from api.services import Services

# Native runtime limits are also set by Services before its imports.
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"


@pytest.fixture(scope="session")
def database_rows():
    return [{"id": 1, "L_ListingID": "fixture-1", "L_City": "San Diego",
        "L_Keyword2": 3, "LM_Dec_3": Decimal("2.5"), "L_SystemPrice": Decimal("750000"),
        "PoolPrivateYN": "1", "PoolFeatures": "Private",
        "L_Remarks": "This home has 3 bedrooms and 2.5 bathrooms. Enjoy a covered patio and renovated kitchen."}]


@pytest.fixture(scope="session")
def client(database_rows):
    def factory(settings):
        service = Services(settings, executor=lambda sql, params: database_rows,
                           database_probe=lambda: True)
        return service
    with TestClient(create_app(services_factory=factory), raise_server_exceptions=False) as client:
        yield client


@pytest.fixture
def make_client(client):
    opened = []

    def make(*, settings=None, executor=None, probe=None, overrides=None, client_ip="203.0.113.10"):
        # Reuse actual loaded objects for isolated failure/DB tests; never substitute
        # fabricated NLP outputs. Construct a fresh structured pipeline per client.
        factories = {name: (lambda obj=obj: obj) for name, obj in
                     client.app.state.services.components.items() if name != "structured"}
        factories.update(overrides or {})
        def factory(config):
            return Services(config, executor=executor, database_probe=probe, factories=factories)
        context = TestClient(create_app(settings or Settings(), services_factory=factory),
                             raise_server_exceptions=False, client=(client_ip, 50000))
        opened.append(context)
        return context.__enter__()
    yield make
    for context in reversed(opened):
        context.__exit__(None, None, None)


@pytest.fixture(autouse=True)
def isolate_operational_state(request):
    # The original contract suite shares real models. Reset only process-local
    # controls per test so unrelated tests do not consume each other's IP budget.
    # Production rate limiting is still enabled, including within every test.
    if "client" in request.fixturenames:
        shared = request.getfixturevalue("client")
        shared.app.state.cache.clear()
        shared.app.state.rate_limiter.clear()
