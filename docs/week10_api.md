# Week 10 — REST API implementation and acceptance

Implemented December 6, 2026: an isolated Python 3.11 API runtime, application
factory/lifespan, ten typed endpoints, dependency injection, readiness, safe
HTTP errors, and regression tests. Existing NLP sources, trained artifacts,
evaluation reports, and historical predictions are unchanged.

Phases 4–5 add bounded TTL/LRU response caching, a strict rolling-window IP
limiter, structured request logging, immediate overload handling, and complete
OpenAPI examples. Phases 6–7 add source-allowlisted Docker packaging, verified
Linux ARM64 wheel resolution/hashes, read-only runtime assets, and final acceptance
checks. **Docker Linux ARM64 build, health, offline inference, and local/container
parity now pass; live MySQL remains unverified.** Existing model quality claims
and limitations are unchanged. See the final targeted deployment results below.

## Environment and dependencies

The isolated environment is `.venv/idx-nlp-api` under the repository. It is a
Python 3.11.16 venv, not a globally registered Conda environment. It has its own
site-packages; `idx-nlp` was not modified. The interpreter's standard library
comes from the original Python installation, as with a normal venv.

`requirements-api.txt` pins direct runtime dependencies;
`requirements-api-test.txt` adds pytest/HTTPX. `requirements-api-lock.txt` records
the complete installed runtime **and test** dependency set from the verified
macOS arm64 installation. It is not a Linux/container portability claim.

| Dependency | Installed version |
| --- | --- |
| FastAPI / Pydantic / Uvicorn | 0.142.4 / 2.13.5 / 0.54.0 |
| Starlette / AnyIO | 1.10.0 / 4.16.0 |
| NumPy / pandas | 1.26.4 / 2.0.3 |
| scikit-learn / SciPy / joblib | 1.9.1 / 1.17.1 / 1.6.0 |
| NLTK | 3.8.1 |
| Sentence Transformers / Transformers | 6.2.0 / 5.22.1 |
| PyTorch / FAISS CPU | 2.14.1 / 1.14.3 |
| rank-bm25 / mysql-connector-python | 0.2.2 / 8.0.33 |
| pytest / HTTPX | 7.4.0 / 0.28.1 |

spaCy, Jupyter, and plotting libraries are unnecessary for these inference
paths and are excluded. This resolves spaCy 3.6's Pydantic 1 restriction without
upgrading frozen code. Dependency installation and `pip check` passed in the
new environment; `pip check` also passed in the unchanged legacy environment.

The first semantic inference attempt with default native thread settings
segfaulted in the new pip environment. A bounded native runtime succeeded:
startup sets OMP/OpenBLAS/MKL threads to one, disables tokenizer parallelism,
and sets PyTorch/FAISS thread counts explicitly. These are runtime scheduling
settings, not changed models or algorithms. Concurrent real semantic requests
are tested. Do not remove these limits without revalidating the target platform.

To recreate this environment on a compatible host:

```sh
cd '/Users/jjyqian/IDX Exchange NLP'
/Users/jjyqian/miniforge3/envs/idx-nlp/bin/python -m venv --copies .venv/idx-nlp-api
.venv/idx-nlp-api/bin/python -m pip install -r requirements-api-lock.txt
.venv/idx-nlp-api/bin/python -m pip check
```

The initialization code never downloads a model, trains, builds embeddings,
or regenerates an index. It verifies the required files against
`api/artifact_manifest.json` before loading them. The existing MiniLM Hub cache
must contain snapshot `1110a243fdf4706b3f48f1d95db1a4f5529b4d41` with the matching
`refs/main` and weights/tokenizer/config files. The English Punkt resource must
match its frozen SHA-256. In this checkout both resources are already present
in the user's Hugging Face and NLTK data directories. Another host needs these
authorized, verified assets prepared separately; copying source alone is not
sufficient. Missing or mismatched resources yield unavailable capabilities.

## Start and inspect the API

```sh
cd '/Users/jjyqian/IDX Exchange NLP'
API_ENABLE_DATABASE=false API_REQUIRE_DATABASE=false \
  .venv/idx-nlp-api/bin/python -m uvicorn api.main:create_app \
  --factory --host 127.0.0.1 --port 8000 --workers 1 --no-access-log --no-proxy-headers
```

- Swagger UI: <http://127.0.0.1:8000/docs>
- OpenAPI schema: <http://127.0.0.1:8000/openapi.json>
- ReDoc: <http://127.0.0.1:8000/redoc>
- Liveness: <http://127.0.0.1:8000/health>
- Readiness: <http://127.0.0.1:8000/ready>

The factory imports no expensive NLP models. Lifespan initializes each shared
dependency once, independently records unavailable capabilities, and releases
the service container at shutdown. Models are never reloaded per request.
Blocking inference and database probes run in a bounded AnyIO worker pool,
while `/health` stays on the event loop. Inference admissions beyond available
slots receive 503 immediately; readiness has its own one-worker gate. Shared semantic and summarization
operations have locks; structured search uses the same classifier/summarizer
locks as their standalone endpoints. The default offload concurrency is four.

Use one process for deployment. Multiple workers each load their own models.
`--no-access-log` avoids raw URLs/query strings in Uvicorn access logs. The API
emits allowlisted JSON request records through Python logging.
`--no-proxy-headers` is essential: Uvicorn must preserve the actual socket peer
so the API can apply its own explicit trusted-proxy policy. Do not enable
server-side proxy rewriting independently of this policy.

## Endpoint contracts

All request objects reject unknown fields. Queries are nonblank strings of at
most 2,000 characters. Entity/compliance text is nonblank and at most 20,000
characters. Listing remarks may be empty or missing where the existing module
supports it. Bodies are limited to 256 KiB, counting actual streamed bytes.
Numeric request fields reject inappropriate coercion, negative values, and
nonfinite values. Prices/bathrooms are bounded at 1e15; integer source counts
at 1,000,000. These HTTP bounds do not alter the frozen extraction algorithms.

| Route | Input | Output/semantics |
| --- | --- | --- |
| POST `/search` | `query`, `top_k` 1–100 (default 5), `method` semantic/bm25 | Existing ranked hits, score type, corpus/model fingerprints, corpus size, `structured_filters_enforced:false`. |
| POST `/search/structured` | `query`, `summary_method` hybrid/extractive/lead2 | Existing Week 8 filters, intent, pre/post checks, supported results, limit, `has_more`, status/reason. |
| POST `/parse-query` | `query` | Existing normalized query and parser filters, validation errors, pre-query answerability. No DB access. |
| POST `/extract-entities` | `text` | Exact spans plus `extract_all` values. Explicit Unicode-code-point offset units and exclusive end. |
| POST `/extract-signals` | `listing` | Existing entities, amenities, nullable flags, keywords, property condition. |
| POST `/classify-intent` | `query` | Existing Hybrid label, confidence, low-confidence flag, probabilities. Threshold remains 0.60. |
| POST `/summarize` | `remarks`, `source_fields`, `method`, `num_sentences` 2/3 | Summary, availability, supported evidence/conflicts, and Hybrid evidence where applicable. |
| POST `/check-compliance` | `text` | Unchanged v1.2 status, review/publication flags, severity, findings/offsets, plus rule version. |
| GET `/health` | None | Process liveness and API version. |
| GET `/ready` | None | Capability readiness and separately identified database readiness/requiredness. |

Semantic/BM25 retrieval uses the frozen **1,000-listing** CSV and returns its
original remarks. It does not enforce numeric/geographic filters. The prior
10,000-listing benchmark did not replace this corpus. No implicit routing from
structured SQL to semantic retrieval occurs.

Source fields use explicit RETS names: `L_ListingID`, `L_City`, `L_SystemPrice`,
`L_Keyword2`, `LM_Dec_3`, `PoolPrivateYN`, `PoolFeatures`, `FireplaceYN`,
`GarageYN`, `ViewYN`, `View`, and `PropertyCondition`. Summary aliases
`BedroomsTotal`, `BathroomsTotalDecimal`, `ListPrice`, and `City` are accepted.
Signal requests additionally accept `L_Remarks`. Unsupported source keys are
rejected. Unknown bounded database flag strings retain the existing extractor's
unknown/null semantics. Missing is never automatically converted to false.
Week 6 still derives bedroom/bathroom/sqft entities from remarks; accepting a
source count does not change that frozen algorithm's precedence.

Original text is not stripped or normalized for entity/compliance extraction.
`start`/`end` count Unicode code points, not UTF-8 bytes or JavaScript UTF-16
units. Summaries remain deterministic. `num_sentences` is the existing requested
budget, not a guarantee of that many sentences when evidence is insufficient.
Lead2 accepts only two and remains an unfiltered baseline. Evidence is explicitly
not human-verified. The compliance route is a screening operation, not a legal
verdict or publication action; it cannot accept client rules or approval flags.

## Database configuration and readiness

Database access is **disabled by default**. The app never reads `.env`, prompts
for credentials, defaults to a root account, or assumes old credentials are safe.
Live MySQL was not tested or contacted for this phase.

To enable it later, provision a new authorized read-only account and supply
`IDX_MYSQL_HOST`, `IDX_MYSQL_PORT`, `IDX_MYSQL_USER`, `IDX_MYSQL_PASSWORD`, and
`IDX_MYSQL_DATABASE` through a secure runtime environment. Existing `MYSQL_*`
and `DB_*` aliases remain supported by `scripts/database_config.py`.
Set `API_ENABLE_DATABASE=true`. Set `API_REQUIRE_DATABASE=true` as well when
successful live structured search is a requirement of that deployment.
Never put credential values into these files or command examples.

The API injects the existing noninteractive `mysql_settings()` into
`MySQLExecutor`, avoiding the Week 8 fallback's hardcoded database selection.
The configured database must contain `rets_property`, including `id`,
`L_ListingID`, `L_Remarks`, `L_City`, `L_SystemPrice`, `L_Keyword2`, `LM_Dec_3`,
`PoolPrivateYN`, and `PoolFeatures`. A readiness check issues a read-only
column/access probe with `LIMIT 0`. Nonempty credentials alone never establish
readiness. Connector connection timeout remains five seconds; a strict
query-execution deadline is not implemented in this phase.

All independent NLP capabilities are required for overall readiness. Structured
search/database readiness is optional by default. Consequently `/ready` can
return 200 while reporting `database.ready:false` and `structured.ready:false`.
With the database required, either state makes `/ready` return 503. Health stays
200 for a running process even when a capability is unavailable. Failed model
initialization does not substitute mock outputs; affected routes return 503 and
unaffected routes continue working.

Structured search preserves pre-query rejection before database access, strict
price bounds, parameter binding, post-query evidence checks, and stable bounded
results. Its configured limit is fixed for the process (default 20, range 1–100),
not mutated per request. Fixture executors are supported only through Python
dependency injection. Readiness labels them `mode:injected`; an explicit probe
is required to report them ready. There is no HTTP fixture-mode switch.

Configuration: `API_ENABLE_DATABASE=false`, `API_REQUIRE_DATABASE=false`,
`API_RESULT_LIMIT=20`, `API_MAX_BODY_BYTES=262144`, and
`API_INFERENCE_CONCURRENCY=4` are defaults. Invalid configuration fails with a
sanitized configuration error. A required-but-disabled database is invalid.

## Errors and privacy

422 means invalid input; 413 means an oversized body; 503 means an unavailable
dependency; 500 means an inference/internal/response-contract failure. Completed
domain outcomes such as unsupported constraints, compliance findings, no matches,
or insufficient result evidence retain HTTP 200 with their original reason codes.
Week 8 database/error statuses are explicitly translated to HTTP failures.

Error envelopes contain `error.code`, a safe `message`, server-generated
`request_id`, and optional validation locations/type codes. Submitted input,
unknown field names, exception messages, SQL/parameters, and credentials are not
included. Every request gets an `X-Request-ID`; incoming values are not trusted.
Inference exceptions are converted before the server can log their raw messages.
There are no request-body logs. Original text/evidence may of course appear in
successful NLP responses where the endpoint contract requires it.

## Observed request/response examples

These use synthetic input and actual inference, not response stubs. Responses
below are excerpts; Swagger gives full schemas.

```json
{"text":"🏡 No children. Sunny patio."}
```

POST `/check-compliance` returns 200 with `status:"blocked"`,
`can_publish:false`, `highest_severity:"error"`, and `rule_version:"1.2"`.
Its finding has `matched_text:"No children"`, `start:2`, `end:13`, category
`familial_status`, and rule ID `familial_status.restriction`.

```json
{"remarks":"A 3 bedroom home has 2 bathrooms. Enjoy a covered patio."}
```

POST `/summarize` returns 200 with:

```json
{"summary":"This home with 3 bedrooms and 2 bathrooms is described in the listing. Features include covered patio.","method":"hybrid"}
```

POST `/search` with `{"query":"home with a private pool","top_k":2}` returned
two actual corpus matches with similarities approximately 0.624887 and 0.622500.
Private listing IDs/remarks are omitted from this report. Structured filtering
is explicitly false. Tiny floating-point differences between processes/platforms
are possible.

With database access disabled, POST `/search/structured` for `Find homes` returns
503 with code `DATABASE_UNAVAILABLE`. An unsupported negative-pool query still
returns its original pre-query rejection without attempting database execution.

## Phases 2–3 verification baseline

API suite: **123 passed**, with one third-party OpenTelemetry deprecation warning.
Tests cover all endpoints, real offline NLP loading/inference, direct-adapter
parity, Unicode offsets, optional/required readiness, missing dependencies,
sanitized failures, streamed body limits, event-loop responsiveness, concurrent
semantic calls, and OpenAPI/Swagger. MySQL contract tests use injected synthetic
rows and verify SQL/parameters and existing post-query behavior; they are not live
database integration tests.

Real localhost Uvicorn HTTP smoke checks also passed for health, readiness,
Swagger/OpenAPI, semantic retrieval, summarization, compliance, and the explicit
503 for disabled structured search. The temporary server was stopped afterward.
The native multiprocessing resource tracker emitted a one-semaphore cleanup
warning on that termination; graceful application shutdown completed. Target
platform shutdown/resource behavior still needs deployment verification.

A separate synthetic-input comparison between the legacy and isolated API
environments produced identical intent output, summary text, compliance results,
and semantic ranking. Maximum semantic score difference was
`5.960464477539063e-08`. No historical evaluation was rerun for this comparison.

Existing regression suite in unchanged `idx-nlp`: **629 passed, 4 deselected**.
The two live MySQL tests and both prediction-generation tests were excluded.
Phase 1's result was 630/3: its `dev_generation` selector did not match the
development-only generation test. This phase explicitly excludes
`dev_only_generation` to honor the instruction not to regenerate historical
predictions, even temporarily. No expected assertions were relaxed or historical
predictions/evaluation reports regenerated.

```sh
cd '/Users/jjyqian/IDX Exchange NLP'
PYTHONDONTWRITEBYTECODE=1 .venv/idx-nlp-api/bin/python -B -m pytest \
  -q -p no:cacheprovider tests/api

PYTHONDONTWRITEBYTECODE=1 RUN_MYSQL_INTEGRATION=0 HF_HUB_OFFLINE=1 \
  /Users/jjyqian/miniforge3/envs/idx-nlp/bin/python -B -m pytest \
  -q -p no:cacheprovider tests --ignore=tests/api \
  -k 'not test_mysql_connection and not test_query_parser_to_read_only_mysql_select and not generation_is_reproducible_and_preserves_annotations and not dev_only_generation' -rs

PYTHONDONTWRITEBYTECODE=1 .venv/idx-nlp-api/bin/python -B scripts/verify_week8_release.py
```

Week 8 release verification, all six Week 9 v1.2 source hashes, and the Week 9
fresh dataset/freeze manifest passed. All 111 pre-existing tracked source/model/
document/evaluation files captured before implementation remained byte-identical.
Runtime artifact SHA-256 values:

| Artifact | SHA-256 |
| --- | --- |
| FAISS index | `e03c080a7831cc552f0713f51121d5d0eb067778ab496b3a79fb314ec6239528` |
| Embeddings | `65f28eec48a156cdc0431d64f408224351fb2930076fb98e15c7eeda659af358` |
| Hybrid intent model | `d13e1556e0c2548bbfd38f7b4123ff8550d8fa61e6ceaf347f6209102231b648` |
| Week 5 listing CSV | `feafdc34d51047f0050ad1ce9bc0d8c37889e3e4f2a6359d240d8b086e36afb3` |
| Taxonomy | `92c3e3146aa2418c7087d7451145e260a5fbd8e8744b31f33d17ff9327e54cfc` |
| Valid cities | `9a7f7fcddf87c1d0b49107c0650bf3d5e04bd8851158e9f4cb49ba7fe418c84b` |
| English Punkt | `5cad3758596392364e3be9803dbd7ebeda384b68937b488a01365f5551bb942c` |

## Phases 2–3 scope and remaining work

New files: the `api/` package and runtime artifact manifest; five files under
`tests/api/`; three API requirements files; this document. No pre-existing tracked
files or the eight unrelated untracked Week 8 documents were changed. The ignored
venv is local. Branch remains `feature/week7-query-intent`; no staging, branch
switch, commit, merge, or push occurred.

Remaining: live MySQL credentials/schema verification, Docker/Linux portability,
and target-environment load and deployment verification. Native thread settings and external model/tokenizer
assets must be preserved. The existing security audit's credential-history and
listing distribution issues remain unresolved by this phase. Frozen model quality
limitations and compliance false negatives remain unchanged.

## Phase 4 operational controls

No dependencies were added or changed. The cache, rate limiter, admission gates,
IP parsing, and JSON request logging use the standard library plus the existing
FastAPI/AnyIO runtime. The API version is now **0.2.0**.

### Cache

Successful deterministic responses from `/search`, `/parse-query`,
`/extract-entities`, `/extract-signals`, `/classify-intent`, `/summarize`, and
`/check-compliance` are eligible. Both semantic and BM25 methods are supported.
HTTP errors, every `/search/structured` response (including injected executors),
health/readiness, and documentation responses bypass the response cache.
Completed domain outcomes such as blocked compliance findings or unsupported
query explanations can be cached when they are valid HTTP 200 NLP responses.

Keys hash the route, validated inputs including defaults/options, API version,
model/artifact manifest, and inference/adapter source fingerprints. Object key
ordering is canonicalized; text, whitespace, punctuation, and Unicode are never
normalized by the cache. Leading whitespace therefore produces a separate entry
and preserves exact offsets. A changed artifact/code namespace cannot retrieve
entries created under a previous namespace. Fingerprints are captured at startup;
models and files must not be hot-swapped in a running process. Restart after an
approved artifact/version change.

Payloads are validated against their response models before being serialized to
immutable bytes. Request IDs and headers are added independently on every request.
TTL is fixed from insertion, not extended by hits. Expired entries are purged on
cache access; idle storage is still bounded. LRU eviction enforces both entry count
and total serialized bytes, and oversized entries are not retained. The byte
budget covers payloads, not Python object overhead or model memory. No persistent
cache is written. Concurrent misses may compute the same input more than once;
the concurrency gate bounds that work, and cache operations are atomic.

`X-Cache` is present on responses:

- `HIT`: a validated serialized payload was reused.
- `MISS`: computed successfully and stored after a cache miss.
- `BYPASS`: disabled/excluded endpoint, error, overload, or oversized payload.

`X-Request-ID` is fresh on hits and misses. The frozen summarizer's existing
4,096-entry internal sentence cache remains separate and has no TTL; API cache
expiry does not imply all input-derived model memory has been erased.

### Per-IP admission

Every HTTP request counts, including cached calls, malformed requests, unknown
routes, Swagger/OpenAPI, health, and readiness. The limiter admits at most **10
requests in the preceding rolling one-second window** using a monotonic clock.
The eleventh is rejected with HTTP 429, `RATE_LIMITED`, `X-Cache:BYPASS`, and a
positive integer `Retry-After` value. Admission occurs before body processing,
Pydantic validation, cache lookup, and inference. Rejected attempts do not add
unbounded timestamps; each IP stores at most ten admitted timestamps.

The IP table holds at most 10,000 clients by default. Inactive entries expire
60 seconds after their last attempt. Active buckets are never evicted to make
room for a new client. A full table rejects new clients with HTTP 503 and
`RATE_LIMIT_CAPACITY`; existing clients retain their buckets and limits.
Retry-After is advisory, not a guarantee that the table will have free capacity
on the next attempt. NAT users share their visible IP's budget. Missing/invalid
socket identities use one conservative shared bucket.

Forwarding headers are ignored by default. `API_TRUSTED_PROXIES` accepts an
explicit comma-separated IP/CIDR list, not `*` or hostnames. Only when the socket
peer belongs to this list is a single valid `X-Forwarded-For` chain considered.
The chain is walked from right to left, stopping at the first untrusted address;
a client-supplied leftmost address cannot override that boundary. Invalid,
duplicate, oversized, or overlong chains fall back to the socket peer. IPv4-mapped
IPv6 addresses are canonicalized. `Forwarded` and `X-Real-IP` are not used.
Trust only controlled proxy addresses, not broad networks covering clients.

**Start Uvicorn with `--no-proxy-headers`.** Otherwise Uvicorn can rewrite the peer
before the API sees it and invalidate this trust boundary. The real HTTP smoke
test verifies that spoofed forwarding addresses cannot bypass the limit with the
documented startup configuration.

### Overload and logging

Inference has four admission slots by default and no unbounded waiting queue.
If all are occupied, a cache miss or uncached inference request receives 503,
`INFERENCE_BUSY`, and `Retry-After:1`. Cache hits require no inference slot but
still count against the IP limit. Cancellation cannot release an admission slot
while its underlying native inference is still running.

Readiness uses a separate single-worker gate. If that gate is occupied, another
probe receives 503/`READINESS_BUSY` immediately. Health runs on the event loop.
These probes therefore remain responsive during inference saturation, but still
obey the shared per-IP rate limit. Use appropriate probe frequency/source IPs.
A bounded gate does not impose a native inference or SQL query execution timeout.

Python logger `idx_nlp.requests` emits one JSON record per request to stderr:
`request_id`, `method`, declared `route` template, `status`, `duration_ms`, `cache`,
and `error_code`. Unknown paths are logged as `<unmatched>` and unusual methods
as `OTHER`. No request/response body, raw URL/query string, source text, IP address,
credentials, headers, SQL/parameters, exception message, or traceback is included.
The incoming request ID is ignored. Keep `--no-access-log` to prevent Uvicorn's
separate access logger from exposing raw URLs. Model startup/library messages are
separate from these application request records. Configure external log retention
and rotation as part of deployment; this phase does not create a log file.

The 256 KiB body limit counts actual streamed ASGI bytes, even with absent or
false Content-Length. Oversized requests receive 413 before JSON parsing. Invalid
JSON/input retains sanitized 422 errors. Rate/capacity rejection may take
precedence over body errors because admission happens first.

### Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `API_CACHE_ENABLED` | `true` | Enable response caching; rate limiting remains enabled when false. |
| `API_CACHE_TTL` | `300` | Fixed TTL in seconds (1–86,400). |
| `API_CACHE_MAX_ENTRIES` | `1024` | Entry bound (1–100,000). |
| `API_CACHE_MAX_BYTES` | `33554432` | Total serialized payload budget, 32 MiB by default. |
| `API_CACHE_MAX_ENTRY_BYTES` | `1048576` | Per-entry payload limit, 1 MiB by default. |
| `API_RATE_MAX_IPS` | `10000` | Maximum tracked client identities. |
| `API_RATE_IDLE_SECONDS` | `60` | Idle cleanup threshold; minimum one second. |
| `API_TRUSTED_PROXIES` | empty | Explicit controlled proxy IPs/CIDRs. |
| `API_INFERENCE_CONCURRENCY` | `4` | Admitted inference work; excess gets 503. |
| `API_MAX_BODY_BYTES` | `262144` | Actual request-body byte limit. |
| `API_ENABLE_DATABASE` | `false` | Explicitly enable configured MySQL access. |
| `API_REQUIRE_DATABASE` | `false` | Require successful database readiness. |
| `API_RESULT_LIMIT` | `20` | Fixed structured-search page bound. |

The rate of ten requests per rolling second is fixed, not a configurable bypass.
Both cache and rate limiter are **process-local, reset on restart, and do not
coordinate across workers or replicas**. Multiple workers would multiply the
IP allowance and model memory. Continue to use **one worker**. Distributed
admission/caching would require a different deployment design.

## Phase 5 documentation and curl examples

Swagger and OpenAPI now include synthetic request/response examples for all ten
routes; constraints/options; 400/404/405/413/422/429/500/503 response schemas;
X-Cache/X-Request-ID/Retry-After headers; semantic versus structured distinctions;
Unicode offsets; readiness requirements; and existing accuracy limitations.
`x-model-artifacts` records the runtime hashes, MiniLM revision, compliance v1.2,
and intent threshold. No private listing data is used in documentation examples.
`/ready` documents both readiness and overload/error envelopes for HTTP 503.

Run the startup command above, then use these synthetic requests. Pace commands
or wait one second between groups to avoid consuming more than ten requests
from the same IP. Repeating an eligible POST shows MISS then HIT while request
IDs differ. A ready compliance result is never a legal certification.

```sh
IDX_API_URL=http://127.0.0.1:8000
curl -i "$IDX_API_URL/health"
curl -i "$IDX_API_URL/ready"
curl -i "$IDX_API_URL/search" -H 'Content-Type: application/json' \
  -d '{"query":"home with a pool","method":"semantic","top_k":3}'
curl -i "$IDX_API_URL/search/structured" -H 'Content-Type: application/json' \
  -d '{"query":"Find homes in San Diego under $800k","summary_method":"hybrid"}'
curl -i "$IDX_API_URL/parse-query" -H 'Content-Type: application/json' \
  -d '{"query":"Find 3-bedroom homes in Irvine under $800k"}'
curl -i "$IDX_API_URL/extract-entities" -H 'Content-Type: application/json' \
  -d '{"text":"🏡 3 bedrooms and a private pool."}'
curl -i "$IDX_API_URL/extract-signals" -H 'Content-Type: application/json' \
  -d '{"listing":{"L_Remarks":"A 3 bedroom home with a private pool."}}'
curl -i "$IDX_API_URL/classify-intent" -H 'Content-Type: application/json' \
  -d '{"query":"I want to schedule a tour this weekend"}'
curl -i "$IDX_API_URL/summarize" -H 'Content-Type: application/json' \
  -d '{"remarks":"A 3 bedroom home has 2 bathrooms. Enjoy a covered patio.","method":"hybrid"}'
curl -i "$IDX_API_URL/check-compliance" -H 'Content-Type: application/json' \
  -d '{"text":"🏡 No children. Sunny patio."}'
```

Structured search returns 503 when MySQL is disabled; unrelated routes work.
The existing model caveats remain: limited entity/signal coverage, heuristic
intent confidence, Hybrid held-out ROUGE-L below its target, and seven v1.2
compliance false negatives on the fresh synthetic set. See the existing Week 3,
6, 7, 8, and 9 reports; no scores or detection rules were changed here.

### Reproducible operational tests

```sh
cd '/Users/jjyqian/IDX Exchange NLP'
PYTHONDONTWRITEBYTECODE=1 .venv/idx-nlp-api/bin/python -B -m pytest \
  -q -p no:cacheprovider tests/api
```

The original 123 contract tests are retained. Their shared-model fixture clears
only cache/rate state between independent tests; neither the production rate
limit nor any original assertion is disabled. Operational tests use injected
monotonic clocks for deterministic expiry/recovery and real concurrent calls for
atomicity, overload, cancellation, and responsiveness. The original regression
command above retains the same four exclusions; no historical generation runs.

For actual HTTP smoke checks and a latency comparison, start a **fresh, otherwise
idle** API process on port 8010 using one worker and both safety flags:

```sh
API_ENABLE_DATABASE=false API_REQUIRE_DATABASE=false \
  .venv/idx-nlp-api/bin/python -m uvicorn api.main:create_app \
  --factory --host 127.0.0.1 --port 8010 --workers 1 \
  --no-access-log --no-proxy-headers
```

In another terminal:

```sh
cd '/Users/jjyqian/IDX Exchange NLP'
.venv/idx-nlp-api/bin/python scripts/benchmark_week10_api.py \
  --base-url http://127.0.0.1:8010 --samples 20 --interval 0.13
```

This checks Swagger/OpenAPI, ten accepted requests followed by 429, distinct
request IDs, cached requests counting toward the limit, ignored spoofed XFF,
recovery, and sanitized privacy sentinels. It then measures sequential localhost
HTTP response-cache misses and hits for the same 20 inputs per endpoint. Distinct
whitespace variants create separate exact-text keys. It includes HTTP/JSON
transfer and the first inference in each pass, but excludes model startup;
underlying model caches may be warm. It prints timings/statuses only, not private
listing results. It is not a load test or a performance guarantee.

### Prior Phase 4–5 measured results (December 6, 2026)

Final API suite: **154 passed**, including all original 123 tests and 31 additional
operational cases. One unchanged third-party OpenTelemetry deprecation warning.
Legacy regression suite: **629 passed, four documented exclusions**, unchanged
from Phases 2–3. `pip check` passed; requirements and the isolated environment's
packages were not modified.

Real Uvicorn smoke: passed. The burst produced one MISS, nine HITs, then one 429
with Retry-After; all eleven request IDs differed. Spoofed XFF did not bypass
admission. Recovery, Swagger/OpenAPI, and privacy-error smoke checks passed.
The final server log contained **99** JSON request records, all with exactly the
allowlisted fields and unique request IDs. The HTTP privacy sentinel was absent
from the entire server log and tested error responses. Unknown paths were logged
as `<unmatched>`. The temporary server was stopped after verification.

Measurements used Python 3.11.16 on macOS 26.6.2 arm64, one Uvicorn worker,
20 samples per pass/endpoint, and a 0.13-second pause between measured requests.
These are API response-cache misses versus hits, not cold-model versus warm-model
benchmarks. The first inference is included; other internal NLP caches may be warm.

| Endpoint | Cache | Samples | Median ms | Mean ms | p95 ms |
| --- | --- | ---: | ---: | ---: | ---: |
| `/search` semantic, top 3 | MISS | 20 | 16.935 | 24.104 | 22.686 |
| `/search` semantic, top 3 | HIT | 20 | 2.745 | 2.654 | 3.070 |
| `/summarize` hybrid | MISS | 20 | 4.846 | 5.689 | 5.630 |
| `/summarize` hybrid | HIT | 20 | 2.760 | 2.563 | 3.253 |

These two local workloads do not establish performance across machines, payload
sizes, concurrency levels, or databases. No historical evaluation was rerun.

Integrity checks passed for Week 8's release freeze, Week 9's source freeze and
fresh dataset/freeze manifest, all six runtime artifact checksums, the English
Punkt resource, and every recorded MiniLM snapshot file. Of 185 pre-phase file
captures, only the six intended files below changed; **179 other pre-existing
files remained byte-identical**, including frozen NLP implementations/artifacts,
historical evidence, requirements files, and the eight untracked Week 8 documents.

New Phase 4–5 files:

- `api/cache.py`, `api/rate_limit.py`, `api/operations.py`, `api/middleware.py`.
- `api/documentation.py`, `api/examples.json`.
- `tests/api/test_cache_controls.py`, `tests/api/test_rate_controls.py`,
  `tests/api/test_operations.py`.
- `scripts/benchmark_week10_api.py`.

Modified Phase 2–3 files: `api/config.py`, `api/main.py`, `api/routes.py`,
`api/errors.py`, `tests/api/conftest.py`, and this document. No original contract
assertions were changed. No new dependency, Docker file, model training, artifact
regeneration, staging, commit, branch switch, merge, or push was performed.
Branch remains `feature/week7-query-intent`; Week 10 files remain untracked.

Remaining limitations are live MySQL verification, Docker/Linux portability and
target deployment/load testing, process-local controls, the existing native
runtime warnings/thread restrictions, and frozen NLP quality limitations. These
operational changes do not resolve historical credential exposure or data-sharing
rights. No credential values were loaded from `.env`, used, printed, or stored by
this phase's verification.

## Phase 6 deployment architecture

```mermaid
flowchart LR
    A[Single Uvicorn worker] --> B[Request ID / per-IP admission / body limit]
    B --> C[Strict Pydantic validation]
    C --> D[TTL/LRU response cache]
    D --> E[Bounded inference admission]
    E --> F[Shared frozen NLP services]
    F --> G[Verified read-only assets]
    E --> H[Optional parameterized MySQL search]
    A --> I[Independent liveness / readiness]
```

Only the seven deterministic NLP operations use the cache; structured search
bypasses it. Docker adds checksum preflight before Uvicorn starts, then the existing
lifespan initializes models once. No API contracts, NLP algorithms, confidence
thresholds, or compliance rules changed in Phases 6–7.

### Image, dependency, and asset boundaries

`Dockerfile` targets **Linux ARM64, CPython 3.11.16, Debian Bookworm**, with the
official Python image's immutable ARM64 manifest digest. `compose.api.yaml` is
separate from the existing database Compose file; do not combine them implicitly.

`requirements-api-linux-arm64.lock` contains **58 exact packages and wheel hashes**.
Cross-platform downloads and SHA-256 verification passed. `deploy/verify_lock.py`
also evaluates transitive dependencies/extras with Linux/aarch64 markers: macOS pip
cross-platform resolution alone still evaluates some requirements on the host.
The default PyTorch wheel introduced Linux CUDA requirements. The matching official
**2.14.1+cpu** wheel resolves those without changing models. All other direct
runtime pins match the local API. Neither existing environment was upgraded.

The image installs with `--require-hashes --only-binary=:all: --no-deps`, then runs
`pip check`. Base and wheel bytes are pinned, making dependency inputs reproducible;
this is not a bit-identical image-layer claim. **Native Linux imports, artifact
deserialization, and inference now pass in the container.** ARM64 is the verified
target; AMD64 needs a separate lock and acceptance run.

The default-deny `.dockerignore` admits exactly **39 files**, enumerated in
`deploy/build-context.txt`. Docker `COPY` statements name exact files: API sources,
18 frozen inference modules, deployment startup/probe helpers, manifests, and the
Linux lock. Credentials, `.env` files, Git history, SQL dumps, tests, documents,
datasets, model binaries, embeddings, virtual environments, and caches are excluded.
No broad `COPY .`, credential build arguments, or dataset embedding is used.

The image runs as UID/GID **10001**, one Uvicorn worker, no reload, native threads
set to one, and both safety flags. Compose adds a read-only root filesystem,
read-only assets, 64 MiB temporary filesystem, dropped capabilities,
no-new-privileges, 128 PID limit, two CPUs, and a 2 GiB memory limit. These are
initial budgets, not verified production sizing. A user-defined bridge network
publishes only host-loopback port 8000. This network permits egress; it is not an
external-network firewall. Offline flags prevent model downloads, and model startup
was additionally verified in a separate `--network none` container. The readiness health check runs
every 30 seconds with a 120-second start period. Probes still obey IP rate limits.

Assets are mounted, never baked into the image. `deploy.prepare_assets` verifies
and copies existing bytes to a new destination outside the repository. It refuses
existing destinations, dereferences verified Hub cache links, and never downloads,
converts, trains, or rebuilds. Keep the bundle under a private host parent. The
bundle here contains exactly **17 files / 95,168,810 bytes**:

- Existing FAISS index, listing CSV, hybrid intent joblib model, taxonomy, city
  vocabulary: five files.
- Ten frozen MiniLM snapshot files plus the matching `refs/main`.
- Frozen Python 3 English Punkt pickle.

The embeddings `.npy` is unnecessary for inference and is omitted; its original
checksum remains part of repository acceptance. `/app/data` points to the mounted
data, and `HF_HUB_CACHE`/`NLTK_DATA` point into the same mount. Hub and Transformers
offline flags are set before imports. Preflight rejects missing, extra, modified,
or symlinked assets, incorrect revision, or altered frozen sources before loading.
Failures log only `DEPLOYMENT_INTEGRITY_FAILED`. Existing API artifact checks remain.

### Docker startup

Start Docker Desktop, then run these commands from this checkout. Default NLP
deployment needs no database credentials. `--env-file /dev/null` prevents Compose
from automatically reading the existing repository `.env`.

```sh
cd '/Users/jjyqian/IDX Exchange NLP'
docker version
IDX_API_RUNTIME_PARENT=$(mktemp -d /tmp/idx-api-runtime.XXXXXX)
export IDX_API_ASSETS="$IDX_API_RUNTIME_PARENT/assets"
PYTHONDONTWRITEBYTECODE=1 .venv/idx-nlp-api/bin/python -B -m deploy.prepare_assets \
  --destination "$IDX_API_ASSETS" \
  --hub-cache "$HOME/.cache/huggingface/hub" \
  --punkt "$HOME/nltk_data/tokenizers/punkt/PY3/english.pickle"
docker compose --env-file /dev/null -f compose.api.yaml config --quiet
docker compose --env-file /dev/null -f compose.api.yaml build
docker compose --env-file /dev/null -f compose.api.yaml up -d --wait --wait-timeout 180
curl -i http://127.0.0.1:8000/ready
```

`IDX_API_ASSETS` is a required host directory, not a credential. For persistence,
use a new directory under a private operator-owned parent instead of `/tmp`. Local
possession of a dataset does not grant distribution rights. Default Compose
explicitly disables MySQL. An authorized database needs explicit runtime
configuration, network reachability, and a newly provisioned read-only account;
never put credentials in build arguments, Compose files, or the commit allowlist.

### Docker verification status and reproduction

Docker Desktop **4.79.0**, Engine **29.5.3**, and Compose **v5.1.4** were available
for the final targeted run. The earlier daemon-availability blocker is resolved.
The exact locked image built successfully; all 58 installed packages matched the
Linux lock and `pip check` passed. The corrected deployment became healthy in
**10.754 seconds**, including health-check polling. Non-root UID 10001, read-only
root/assets, single worker, thread limits, and localhost-only publishing passed.

Real Linux inference and local/container parity passed across all 12 cases for
the ten routes. A separate non-root `--network none` container initialized all
models using only the mounted files. No models were downloaded or artifacts rebuilt.
Every image layer was audited: 46,420 regular files across ten layers, with exact
hash matches for the 37 application files. No prohibited file paths or known
historical credential values were found. No image was published.

After successful startup, verify the following. For parity, start the local API
on 8010 using the one-worker command above; leave the container on 8000. The HTTP
client expects default disabled-DB behavior and prints no listing bodies.

```sh
docker compose --env-file /dev/null -f compose.api.yaml ps
docker compose --env-file /dev/null -f compose.api.yaml exec -T api \
  python -c 'import os; assert os.geteuid() == 10001; print("non-root verified")'
docker compose --env-file /dev/null -f compose.api.yaml exec -T api \
  python -c 'from deploy.entrypoint import preflight; print(preflight())'
docker compose --env-file /dev/null -f compose.api.yaml exec -T api \
  python -c 'import os; assert os.environ["HF_HUB_OFFLINE"] == "1"; assert os.environ["TRANSFORMERS_OFFLINE"] == "1"; print("offline flags verified")'
.venv/idx-nlp-api/bin/python -B scripts/acceptance_week10_api.py \
  --base-url http://127.0.0.1:8000 --compare-url http://127.0.0.1:8010
docker stats --no-stream --format '{{.Name}} {{.CPUPerc}} {{.MemUsage}}'
```

The HTTP acceptance client exercises all ten routes, semantic/BM25 inference,
Swagger/OpenAPI, strict validation, malformed/oversized/chunked bodies, privacy
sentinels, caching, overload, rate limiting and output parity (float tolerance 1e-6).
Health checks can consume the same source IP budget; use an otherwise idle process
and account for probes when interpreting bursts.

Audit an unmounted image separately from its asset-containing runtime:

```sh
docker run --rm --network none --entrypoint python idx-nlp-api:week10 -c \
  'from pathlib import Path; import json; r=Path("/app"); actual={str(p.relative_to(r)) for p in r.rglob("*") if p.is_file()}; expected=set(json.loads((r/"deploy/runtime-sources.json").read_text())); expected|={"api/"+name for name in "__init__.py artifact_manifest.json cache.py config.py documentation.py errors.py examples.json main.py middleware.py operations.py rate_limit.py routes.py schemas.py services.py".split()}; expected|={"requirements-api-linux-arm64.lock","deploy/runtime-sources.json","deploy/runtime_assets.py","deploy/entrypoint.py","deploy/healthcheck.py"}; assert actual==expected; assert not (r/"data").exists(); print("image application allowlist verified")'

docker compose --env-file /dev/null -f compose.api.yaml logs --no-color --no-log-prefix api | \
  .venv/idx-nlp-api/bin/python -c 'import sys,json; s=sys.stdin.read(); assert "ACCEPTANCE-PRIVATE-SENTINEL" not in s; rows=[json.loads(x) for x in s.splitlines() if x.startswith("{\"request_id\"")]; fields={"request_id","method","route","status","duration_ms","cache","error_code"}; assert rows and all(set(x)==fields for x in rows); print("safe request records:",len(rows))'
docker compose --env-file /dev/null -f compose.api.yaml down --timeout 30
```

Record health before shutdown and inspect exit/warning behavior. The image audit
covers `/app`, not an exhaustive package/base-image security audit. The final run
also scanned every exported layer for prohibited paths and known historical
credential bytes. The following commands reproduce the now-executed checks.

Verify dependency downloads without installing into existing environments:

```sh
.venv/idx-nlp-api/bin/python -m pip download --require-hashes --only-binary=:all: \
  --no-deps --platform manylinux_2_28_aarch64 --platform manylinux2014_aarch64 \
  --python-version 3.11 --implementation cp --abi cp311 \
  -r requirements-api-linux-arm64.lock --dest /tmp/idx-api-linux-wheels
.venv/idx-nlp-api/bin/python -B -m deploy.verify_lock --wheelhouse /tmp/idx-api-linux-wheels
```

References: Docker [build-context isolation](https://docs.docker.com/build/concepts/context/)
and pip [hash-checked repeatable installs](https://pip.pypa.io/en/stable/topics/repeatable-installs/).

## Initial Phase 7 local acceptance (before targeted Docker verification)

Executed December 6, 2026, on macOS 26.6.2 ARM64 / Python 3.11.16:

- **169 API tests passed**: all 154 previous tests plus 15 deployment checks.
- **629 original regressions passed, four deselected**, using the exact command
  above. No historical predictions or evaluation results were regenerated.
- `pip check` passed; both original environments and their package sets remain.
- All ten routes were exercised through Uvicorn, including all five required
  endpoints. Disabled structured search returned sanitized 503 for an executable
  query and ordinary 200 for an unsupported query rejected before SQL execution.
- A staged process containing only the Docker source allowlist and verified bundle
  initialized offline and matched local outputs across 12 cases. This uses the
  existing **macOS** venv and is not Linux/container parity evidence.
- Strict validation, malformed/oversized/chunked bodies, Swagger/OpenAPI, request
  IDs, caching, rate limiting, and inference overload passed real HTTP checks.
- All **110 local plus 12 staged** request records used the approved fields and
  unique IDs within each process. Sentinels were absent from complete logs/errors.
- Both temporary servers completed application shutdown. Existing warnings include
  macOS PyTorch redirect support, offline Hub cache fallback, and one API-suite
  OpenTelemetry deprecation warning. No container warning behavior is claimed.

### Modest concurrency measurements

Start a fresh local server on 8010, then run:

```sh
.venv/idx-nlp-api/bin/python -B scripts/acceptance_week10_api.py \
  --base-url http://127.0.0.1:8010
```

One client IP, three waves of ten synchronized threads for cached and uncached
work, then one wave of 30 for rate limiting. Each wave's 1.05-second recovery pause
is included in throughput. Uncached work uses distinct synthetic ~17,600-character
extractive-summary inputs. Latencies include successful and rejected responses.

| Workload | Attempts | HTTP results | Cache results | Attempts/s | Successes/s | Median ms | p95 ms |
| --- | ---: | --- | --- | ---: | ---: | ---: | ---: |
| Cached compliance | 30 | 30 × 200 | 30 HIT | 9.394 | 9.394 | 6.278 | 8.012 |
| Uncached summary | 30 | 14 × 200; 16 × 503 `INFERENCE_BUSY` | 14 MISS; 16 BYPASS | 8.678 | 4.050 | 35.953 | 108.008 |
| Spoofed-XFF rate burst | 30 | 10 × 200; 20 × 429 | 10 HIT; 20 BYPASS | 27.896 | 9.299 | 10.650 | 13.669 |

These include client/HTTP/scheduling overhead and are not production capacity
guarantees. Overload counts depend on scheduling; bounded concurrent work is the
invariant, not exactly four successes per wave. The rate burst admitted exactly ten
and provided valid `Retry-After` for twenty rejections. Existing tests independently
verify probe responsiveness and cancellation safety during inference saturation.
Post-load RSS was 508,688 KiB (local) and 599,248 KiB (staged): snapshots, not peaks
or Linux sizing. Prior sequential cache measurements remain recorded above.
Content-free aggregate evidence is in `docs/week10_verification.json`.

### Integrity, security, and submission

Week 8 release verification, Week 9 v1.2 source freeze and fresh dataset/freeze
hashes, six runtime artifact hashes, Punkt, and all ten MiniLM files passed.
Of **195 pre-phase tracked/nonignored files**, only this API guide changed; **194
remain byte-identical**, including prior API code/tests, frozen sources/artifacts,
historical outputs, requirement files and the eight pre-existing Week 8 documents.
Ignored environments/private data were not rewritten; frozen private assets have
their separate manifest verification. No training, rebuilding, or conversion occurred.

The exact proposed commit list is `docs/week10_submission_files.txt`; it excludes
Week 8 documents and all data/model/cache/environment files. Run:

```sh
.venv/idx-nlp-api/bin/python -B -m deploy.audit_submission
git diff --check
git status --short --branch
```

The audit checks allowlisted paths, whitespace, known historical credential values,
common secret signatures, and private listing excerpts. It is bounded, not a
certificate of all secret formats or redistribution rights. Three previously
identified credential-containing blobs remain reachable in local Git history.
No matching old values remain in current tracked files or the Week 10 allowlist.
**Rotation is not evidenced; historical exposure remains unresolved.** No old
credential was used, printed, or copied into new files.

No credential values were configured in the process environment under supported
aliases. Configuration filenames/code were inspected without reading/printing
`.env` values. No live database connection was attempted. Connectivity, schema
access, filters, limits, answerability and summaries retain a live verification gap;
fixtures cover their contracts and failures without blocking independent NLP.

Implementation and local acceptance are complete to the extent executable here.
The initial Docker gap is resolved by the targeted results below. Authorized
live MySQL verification is still required where applicable. Public submission additionally
requires resolving credential history and previously tracked data distribution
rights. Process-local controls, missing SQL execution deadlines, no API auth/TLS,
external Swagger assets, and frozen NLP quality limits remain deployment assumptions.
Bind locally by default and provision wider exposure deliberately.

Branch remains `feature/week7-query-intent`. Week 10 files remain untracked; no
tracked source, branch, Git index, commit, remote, or history was changed.


## Final targeted Docker verification

Executed December 6, 2026 on Linux 6.12.76-linuxkit aarch64, glibc 2.36,
Python 3.11.16. The existing deployment was used, with only two necessary fixes:

1. `api/services.py` now hashes `tokenizers/punkt/PY3/english.pickle`, the same
   frozen resource NLTK loads. `find()` checked for an unversioned path before
   redirecting; a fuller local NLTK installation masked its absence in the minimal
   bundle. No pickle bytes, tokenizer behavior, or frozen implementation changed.
2. `compose.api.yaml` uses a bridge network because the internal-only network
   produced an empty published-port mapping on Docker Desktop. The host binding
   remains `127.0.0.1:8000`. This is not an egress-isolated deployment; offline
   model initialization was independently verified with networking disabled.

A regression test emulates the missing unversioned tokenizer resource. The full
API suite now passes **170 tests** (154 prior operational tests plus 16 deployment
checks). The original suite was rerun: **629 passed, the same four exclusions**.
Both existing Python environments and all frozen NLP components remain unchanged.

### Container HTTP and operational results

All ten routes, all seven independent NLP operations, semantic/BM25 search,
Swagger/OpenAPI, exact-text offsets, strict validation, malformed/oversized/chunked
bodies, and sanitized errors passed the existing HTTP acceptance script. All 12
local/container comparisons passed with floating-point tolerance 1e-6. Structured
search retained expected disabled-database 503 and pre-query unsupported 200
behavior; this does not establish live database success.

The existing modest load script also passed in the container:

| Workload | Results | Attempts/s | Successes/s | Median / p95 ms |
| --- | --- | ---: | ---: | --- |
| 30 cached compliance calls | 30 HIT / 200 | 9.351 | 9.351 | 10.030 / 14.195 |
| 30 uncached summaries | 16 MISS / 200; 14 `INFERENCE_BUSY` / 503 | 8.446 | 4.505 | 79.055 / 145.874 |
| 30 simultaneous cached calls with spoofed XFF | 10 HIT / 200; 20 rate-limited / 429 | 27.786 | 9.262 | 14.440 / 18.926 |

The same synthetic workloads, one client IP, and recovery pauses were used.
Latencies include successes and rejections; throughput includes pacing. These
observations are not production performance guarantees. Post-test Docker stats
showed **517.9 MiB / 2 GiB**, five PIDs, and 39.88% CPU at one instant, not a peak.

All **115 container request records** and **12 local-baseline records** used
approved fields and unique IDs. The sensitive sentinel was absent from the full
logs and tested error responses. Startup logged only the expected offline-Hub
cache fallback. `pip check` warned that the non-root cache directory was unwritable
and disabled its cache; dependencies remained valid. The local pytest suite retained
the known OpenTelemetry deprecation warning.

Compose stop completed in **0.521 seconds** including inspection/log collection.
Uvicorn logged completed application shutdown and process completion; the container
returned **143 after SIGTERM**, with no OOM. The verification container/network were
removed, the `--rm` offline helper exited, and the local baseline was stopped.
The locally built image was retained and was not published. Temporary image exports
and the verification-only asset copy were removed; original artifacts remain intact.

### Final integrity and submission disposition

The final artifact preflight verified 17 runtime files and 18 frozen sources;
Week 8/9 release freezes, fresh manifest, all six original runtime hashes, Punkt,
and MiniLM checks passed again. Relative to this targeted run's **213-file**
baseline, six files changed: the API adapter, Compose file, deployment tests, and
three Week 10 reports. **207 files remain byte-identical**, including all eight
unrelated Week 8 documents. No frozen component, model, historical prediction,
requirement lock, or artifact was modified.

The **45-file submission allowlist is unchanged** and passed its bounded secret,
private-excerpt, path, and whitespace audit. No current allowlisted/tracked file
contains the known historical credential. Three exposed historical blobs remain
reachable; rotation/remediation is not evidenced. Previously tracked listing-data
redistribution restrictions also remain unresolved.

No authorized fresh credentials were present under supported database environment
aliases. No live MySQL connection was attempted and no historical credentials were
used. The fixture-based SQL coverage and explicit live-database limitation remain.

**Deployment acceptance passes for the documented Linux ARM64 NLP configuration.**
Live MySQL acceptance remains conditional on authorized access. The implementation
is ready for review/private submission, while unrestricted public publication still
requires credential-history remediation and dataset distribution clearance.
No staging, commit, push, merge, branch change, history rewrite, or image publication
occurred. The exact changes and aggregate evidence are in the final report and
`docs/week10_verification.json`.
