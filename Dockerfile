# Linux ARM64 only: dependency wheels are architecture-specific.
FROM python:3.11.16-slim-bookworm@sha256:bbc491ed39611eede47b1058ad4afb9ea957fb3bf4a7f1b442c6a5628ab93bdc
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HUB_CACHE=/assets/huggingface/hub NLTK_DATA=/assets/nltk_data \
    HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_PROGRESS_BARS=1 \
    TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
    API_INFERENCE_CONCURRENCY=4 API_ENABLE_DATABASE=false API_REQUIRE_DATABASE=false
WORKDIR /app
COPY requirements-api-linux-arm64.lock /app/requirements-api-linux-arm64.lock
RUN test "$(uname -m)" = "aarch64" \
    && python -m pip install --no-cache-dir --require-hashes --only-binary=:all: --no-deps -r requirements-api-linux-arm64.lock \
    && python -m pip check \
    && groupadd --gid 10001 api \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin api \
    && ln -s /assets/data /app/data
COPY api/__init__.py api/artifact_manifest.json api/cache.py api/config.py api/documentation.py api/errors.py api/examples.json api/main.py api/middleware.py api/operations.py api/rate_limit.py api/routes.py api/schemas.py api/services.py /app/api/
COPY scripts/answerability_checker.py scripts/compare_week5_search.py scripts/compliance_checker.py scripts/compliance_context.py scripts/compliance_context_patterns.py scripts/compliance_patterns.py scripts/database_config.py scripts/entity_extractor.py scripts/listing_summarizer.py scripts/query_intent_classifier.py scripts/query_parser.py scripts/sample_week6_signals.py scripts/schema_validator.py scripts/semantic_searcher.py scripts/signal_extractor.py scripts/sql_generator.py scripts/week7_search_pipeline.py scripts/week8_search_pipeline.py /app/scripts/
COPY deploy/runtime_assets.py deploy/entrypoint.py deploy/healthcheck.py deploy/runtime-sources.json /app/deploy/
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 CMD ["python", "/app/deploy/healthcheck.py"]
ENTRYPOINT ["python", "-m", "deploy.entrypoint"]
