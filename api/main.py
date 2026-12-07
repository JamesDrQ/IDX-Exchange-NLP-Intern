"""Application factory. Disable Uvicorn access logs and proxy-header rewriting."""
from contextlib import asynccontextmanager
from hashlib import sha256
import json

import anyio
from fastapi import FastAPI

from api.cache import ResponseCache
from api.config import ROOT, Settings, VERSION
from api.documentation import configure_openapi
from api.errors import install_handlers
from api.middleware import OperationalBoundary
from api.operations import WorkGate, configure_logging
from api.rate_limit import SlidingWindowLimiter
from api.routes import router
from api.services import MANIFEST, Services
from api import schemas


def fingerprint():
    # A conservative namespace includes every inference implementation and artifact,
    # as well as adapter code. Compute once at startup; never mutate assets live.
    names = ('semantic_searcher', 'compare_week5_search', 'entity_extractor', 'signal_extractor',
             'query_parser', 'schema_validator', 'query_intent_classifier', 'week7_search_pipeline',
             'answerability_checker', 'listing_summarizer', 'compliance_checker', 'compliance_patterns',
             'compliance_context', 'compliance_context_patterns')
    paths = [ROOT / 'scripts' / (name + '.py') for name in names]
    paths += [ROOT / 'api' / name for name in ('services.py', 'schemas.py', 'routes.py')]
    hashes = {str(path.relative_to(ROOT)): sha256(path.read_bytes()).hexdigest() for path in paths}
    return sha256(json.dumps([VERSION, MANIFEST, hashes], sort_keys=True).encode()).hexdigest()


def create_app(settings=None, *, services_factory=Services):
    settings = settings if settings is not None else Settings.from_env()

    @asynccontextmanager
    async def lifespan(app):
        configure_logging()
        services = services_factory(settings)
        app.state.services = services
        app.state.inference_gate = WorkGate(settings.inference_concurrency)
        app.state.readiness_gate = WorkGate(1, 'READINESS_BUSY')
        app.state.cache = ResponseCache(settings.cache_ttl, settings.cache_max_entries,
            settings.cache_max_bytes, settings.cache_max_entry_bytes)
        app.state.cache_version = fingerprint()
        app.state.rate_limiter = SlidingWindowLimiter(settings.rate_max_ips, settings.rate_idle_seconds)
        await anyio.to_thread.run_sync(services.initialize)
        try:
            yield
        finally:
            app.state.cache.clear()
            app.state.rate_limiter.clear()
            await anyio.to_thread.run_sync(services.close)

    app = FastAPI(title='Real Estate NLP API', version=VERSION, lifespan=lifespan,
        description='Real-estate retrieval, extraction, query analysis, summaries, and language screening.')
    app.state.settings = settings
    app.state.validation_fields = {field for obj in vars(schemas).values()
        if isinstance(obj, type) and issubclass(obj, schemas.Model) for field in obj.model_fields}
    install_handlers(app)
    app.include_router(router)
    configure_openapi(app)
    app.add_middleware(OperationalBoundary, owner=app, settings=settings, routes=router.routes)
    return app
