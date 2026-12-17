# Week 11: local product integration

Originally implemented and verified December 16, 2026, on `feature/week7-query-intent`,
starting from Week 10 commit `df4425d`. This interface calls the existing
FastAPI service. No endpoint, Swagger page, NLP algorithm, trained artifact,
database configuration, or historical evaluation file was rebuilt or replaced
during that implementation. The user subsequently reported successful manual
database-enabled verification on the same date, recorded separately below.

## Database-disabled endpoint audit

These historical HTTP observations were made against the server on port 8000
with the database disabled. They remain unchanged; the later manual verification
does not replace these results.

| Endpoint | Database disabled | Notes |
| --- | --- | --- |
| GET `/health` | 200 | Process live. |
| GET `/ready` | 200 | All nine independent NLP capabilities ready; database and structured search not ready, optional. |
| POST `/search` semantic | 200 | Frozen corpus, real local model inference. |
| POST `/search` bm25 | 200 | Same frozen corpus, keyword ranking. |
| POST `/parse-query` | 200 | Parsed bounds and pre-query answerability; does not execute SQL. |
| POST `/classify-intent` | 200 | Existing hybrid intent classifier. |
| POST `/extract-entities` | 200 | Original-text spans and extracted values. |
| POST `/extract-signals` | 200 | Amenities, nullable flags, and condition. |
| POST `/summarize` | 200 | Existing source-supported summaries and evidence. |
| POST `/check-compliance` | 200 | Existing v1.2 screening, including blocked-language response. |
| POST `/search/structured`, supported query | 503 | `DATABASE_UNAVAILABLE`. Successful SQL retrieval requires MySQL. |
| POST `/search/structured`, unsupported proximity query | 200 domain rejection | `PARTIALLY_UNDERSTOOD`; rejected before database access. This is not a successful listing search. |

The search CSV contains exactly **1,000 rows and 1,000 unique listing IDs**.
Its only columns are `L_ListingID` and `remarks`, both populated on every row.
The longest remark is 3,788 characters, within the analysis endpoints' limits.
Semantic hits return ID, remarks, and cosine similarity; BM25 hits return ID,
remarks, and a BM25 score. No separate verified address, photo, city, bedroom,
bathroom, price, or live-availability fields are supplied by these endpoints.
Facts extracted from remarks are explicitly labeled as text-derived evidence.

Other local data includes SQL snapshots and historical exports. They are not
imported, exposed, or substituted for the verified API corpus. During the original
database-disabled audit, no live MySQL credentials were configured or reused and
no database query was attempted by the UI while database readiness was false.

## Manual database-enabled verification — December 16, 2026

The following observations were supplied by the user after successful manual
verification. This documentation update did not rerun the application or tests.

- The existing `idx-mysql-local` container was running on port 3306.
- FastAPI started successfully with `API_ENABLE_DATABASE=true` and
  `API_REQUIRE_DATABASE=true`; Streamlit displayed **Structured search available**.
- Structured search for **“3 bed 2 bath under 700k in Irvine”** returned one
  listing satisfying all four constraints: Irvine, 3 bedrooms, 2 bathrooms,
  and a price of **$610,000**, below $700,000.
- The listing summary, source evidence, and conflict warnings were displayed.
  Displaying those elements does not establish that every summarized fact was
  independently verified or that conflicts were resolved.

| Manual session observation | Value |
| --- | ---: |
| Structured search API latency | 236.43 ms |
| End-to-end query workflow | 276.05 ms |
| Dashboard API calls | 11 |
| Dashboard endpoints | 7 |
| Dashboard failures | 0 |
| Useful feedback responses | 1 |

These are observations from the reported local session, not production
benchmarks, latency distributions, or a general relevance evaluation. No listing
identifiers, raw MLS records, or credentials are included here.

This verifies the separate MySQL structured-search flow for the reported query.
Semantic and BM25 retrieval still rank the frozen 1,000-listing corpus without
enforcing structured filters. Hybrid filtered semantic retrieval is not implemented.

## Product flow

- **Search & compare:** submit a query, inspect parsed filters and intent,
  compare semantic and BM25 rankings, and open a listing for summary, evidence,
  entity spans, amenities, language screening, and original remarks.
- **Structured filters:** uses `/search/structured` only when both its capability
  and the database report ready. With MySQL unavailable, the UI still analyzes
  the query and explicitly reports that no listing search ran. With a supported
  executor it renders result summaries/evidence, domain rejection, no matches,
  and `has_more`/result limits. It never silently falls back to semantic results.
- **Listing studio:** analyze pasted remarks with hybrid, extractive, or Lead-2
  summaries. Optional source fields can provide known city, bedrooms, bathrooms,
  and price. Blank values remain unknown. Lead-2 always sends a two-sentence
  budget; it is labeled as an unfiltered baseline. Source-only input generates
  a summary without submitting invalid blank text to extraction/screening.
- **Session metrics:** query submission volume, API latency/failures/cache hits,
  query workflow latency, and optional usefulness feedback. Feedback survives
  navigation and is associated with the submitted query's event.

Semantic/BM25 scores have different scales and are never presented as comparable
probabilities. BM25's zero-score padding is omitted and explained as no positive
keyword match. Query filter parsing is shown separately from enforcement.
Price bounds retain the API's strict comparison semantics; the UI does not
reconstruct or execute SQL. Summaries are automatically source-supported, not
human verified. Language screening is not legal approval.

## Start locally

From the repository root, reuse `.venv/idx-nlp-api`:

```sh
.venv/idx-nlp-api/bin/python -m pip install -r requirements-ui-lock.txt
.venv/idx-nlp-api/bin/python -m pip check
```

`requirements-ui.txt` pins Streamlit 1.55.0 and HTTPX 0.28.1 while constraining
the existing API versions. The UI uses Streamlit's Tornado server: the newer
Starlette-based server had a reproducible favicon/gzip failure with the frozen
API's Starlette version. The chosen release avoids changing that API dependency.
`requirements-ui-lock.txt` records the 21 added packages on macOS arm64;
this is not a Linux deployment lock. All
pre-existing packages retained their versions and `pip check` passed.

For the manually verified structured-search setup, use the existing
`idx-mysql-local` container on port 3306. Supply `IDX_MYSQL_HOST`,
`IDX_MYSQL_PORT`, `IDX_MYSQL_USER`, `IDX_MYSQL_PASSWORD`, and
`IDX_MYSQL_DATABASE` through the runtime environment; do not put credential
values in documentation. Follow the existing
[Week 10 database configuration guide](week10_api.md#database-configuration-and-readiness).
The API does not load `.env` automatically.

Start the API with the database enabled and required. If an API process is
already running with different flags, restart it with these settings:

```sh
API_ENABLE_DATABASE=true API_REQUIRE_DATABASE=true \
  .venv/idx-nlp-api/bin/python -m uvicorn api.main:create_app \
  --factory --host 127.0.0.1 --port 8000 --workers 1 \
  --no-access-log --no-proxy-headers
```

For the original database-disabled mode, use the same command with
`API_ENABLE_DATABASE=false API_REQUIRE_DATABASE=false`. This mode supports
independent NLP and text search, but cannot return structured MySQL results.

Then, in a second terminal:

```sh
.venv/idx-nlp-api/bin/python -m streamlit run streamlit_app.py
```

UI: <http://127.0.0.1:8501>. Existing Swagger: <http://127.0.0.1:8000/docs>.
Run from the repository root so `.streamlit/config.toml` applies. That file
binds the UI to loopback, disables usage telemetry and file watching, and keeps
CORS/XSRF protections enabled. Restart the UI process after editing imported
Python modules because file watching is disabled.

`IDX_API_BASE_URL` optionally configures the upstream API (default
`http://127.0.0.1:8000`). It is operator-only, not a visitor-controlled URL.
HTTP requests have a 3-second connection timeout and a 30-second read timeout;
redirects and environment proxies are disabled. Responses are validated with
the existing lightweight API schemas. The UI does not import model services,
train, regenerate data, download models, or change the API's cache/rate policy.

Refresh service status after a backend configuration change. With the verified
MySQL setup, Streamlit displays **Structured search available**. The manual
result above establishes local SQL success for that query; it does not establish
exhaustive query coverage or production readiness.

## State, errors, and metrics

Forms submit only on an explicit action. Streamlit reruns, navigation, feedback,
and expanding details reuse the last submitted result instead of reissuing
searches. New search submissions clear prior listing details and results first,
so a failed search cannot appear to have returned an older query's matches.
Independent operations retain successful results when another capability fails.
Offline, timeout, invalid-response, validation, overload, and rate-limit failures
are shown safely; raw upstream error bodies are not displayed. Rate limiting
reports `Retry-After` when provided and does not automatically retry requests.

Readiness is refreshed on initial load, on user request, or after 30 seconds
when a rerun occurs. It does not poll in the background. Readiness 503 bodies
can still be inspected to identify the individual available capabilities.

Session metrics retain the latest 500 HTTP call records and 100 query events.
The submission counter covers the whole session and includes query-only
analysis while MySQL is unavailable. Each query event identifies whether an
actual retrieval response completed. API latency includes network time and
errors; health/readiness calls are excluded from the metrics table and median.
Query workflow latency includes interpretation and all requested retrieval calls,
but not a later listing-detail analysis. Cache hits are taken from `X-Cache`.

The usefulness proxy is `Useful votes / all rated submissions`. Partly useful
and not useful votes are in the denominator; absent feedback shows no estimate.
These are self-reported session observations, not a relevance benchmark or a
claim that NLP outperforms keyword search. The query table contains no raw
queries, remarks, listing IDs, or credentials. Results remain in session memory;
the unchanged API may also retain responses in its bounded response cache.
Clear session removes UI inputs/results/metrics, not the API's shared cache.

The implementation follows Streamlit's documented [form submission behavior](https://docs.streamlit.io/develop/api-reference/execution-flow/st.form),
[session state](https://docs.streamlit.io/develop/api-reference/caching-and-state/st.session_state),
and [AppTest](https://docs.streamlit.io/develop/api-reference/app-testing).

## Verification

The original database-disabled verification recorded **207 passing tests**.
Those results and the original browser checks remain historical evidence;
the manual database-enabled session is recorded separately. No tests were rerun
for this documentation update.

```sh
.venv/idx-nlp-api/bin/python -m pytest tests/ui tests/api -q

# Requires the existing database-disabled API on port 8000:
IDX_UI_LIVE_TESTS=1 .venv/idx-nlp-api/bin/python -m pytest tests/ui -q
```

The default suite uses explicit synthetic fixtures for UI edge cases. The live
suite uses the actual HTTP API, real cached models, and real corpus; it checks
comparison, selected-listing analysis, blocked-language screening, metrics,
feedback persistence, disabled-MySQL gating, cache HIT behavior, and zero-match
keyword handling. It saves no private response bodies. Existing API tests also
cover the real NLP components and synthetic SQL executor paths.

Browser verification additionally exercises the real Streamlit server, its
WebSocket session, submitted query results, summary/details, listing studio,
screening findings, and metrics. See [verification evidence](week11_verification.json)
for the original test counts and integrity checks, plus the separately attributed
manual database-enabled observations.

## Four-minute presentation walkthrough

1. **0:00–0:30 — Scope.** Show ready NLP services and **Structured search available**.
   Explain that MySQL filtering and frozen-corpus text ranking are separate paths.
2. **0:30–1:25 — Structured search.** Submit “3 bed 2 bath under 700k in Irvine.”
   Show parsed constraints and inspect the returned result against all four.
   The December 16 manual session returned one match at $610,000; describe this
   as an observed result, not a guarantee for future database contents.
3. **1:25–2:05 — Evidence.** Show the structured result's summary, source evidence,
   and conflict warnings. Distinguish passing query constraints from independently
   verifying all summary facts. Keep listing identifiers and raw records out of
   shared presentation material.
4. **2:05–2:45 — Compare retrieval.** Compare semantic and BM25 results for
   “A home with a private pool and space for entertaining.” Explain that both
   use 1,000 frozen listings without enforced structured filters. Do not compare
   raw score scales or claim a measured accuracy improvement.
5. **2:45–3:20 — Studio.** Use the synthetic text “A 3 bedroom home has 2 bathrooms.
   Enjoy a covered patio. No children.” Show the summary and the screening flag.
6. **3:20–4:00 — Metrics and limits.** Show session activity and usefulness feedback.
   Cite the manual observations separately: 236.43 ms structured API latency,
   276.05 ms workflow time, 11 calls across 7 endpoints, zero failures, and one
   useful response. Explain that these are local observations, not production
   benchmarks, and that MySQL must remain available for structured search.

This deliverable verifies local integration. A recorded demo video and public
hosting are not produced by this local implementation. They remain separate
presentation/deployment work; existing dataset-sharing and deployment constraints
in the Week 10 documentation still apply.

Current limitations include the single-query scope of manual MySQL verification,
no enforced structured filters in semantic/BM25 retrieval, and session feedback
that is not a relevance benchmark. The historical database-disabled tests do
not become database-enabled automated tests through this documentation update.

## Preserved work

All eight pre-existing untracked Week 8 documents remain untracked and byte-for-byte
unchanged, verified against pre-work SHA-256 hashes. No files were staged,
committed, pushed, or deleted. No historical prediction/evaluation output was
regenerated. The FastAPI backend, Swagger UI, API lockfiles, and frozen artifacts
are unchanged.
