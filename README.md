# IDX Exchange Real Estate Listing Intelligence System

A local NLP application for searching real estate listings, tracing summaries back to source evidence, and flagging language for review. Built for the Fall 2026 NLP internship at IDX Exchange.

## Project Overview

Buyers describe what they want in everyday language. Multiple listing service (MLS) records split those details between structured fields and free-text remarks, where abbreviations, missing facts, and conflicting claims make comparisons difficult.

Compare semantic and keyword rankings for preferences like **space for entertaining**. Use MySQL for hard constraints like **under $700,000 in Irvine**. Open a result to see which facts support the summary and where the sources disagree.

**Status** — Weeks 1–11 implementation and Week 12 technical evaluation are complete. FastAPI, Streamlit, and MySQL have been verified locally. Cloud deployment remains open.

### Table of Contents

- [Project Overview](#project-overview) · [Key Features](#key-features) · [System Architecture](#system-architecture) · [Technology Stack](#technology-stack)
- [12-Week Project Roadmap](#12-week-project-roadmap) · [Evaluation Results](#evaluation-results) · [Getting Started](#getting-started) · [Product Demo](#product-demo)
- [API Reference](#api-reference) · [Testing and Reliability](#testing-and-reliability) · [Repository Structure](#repository-structure) · [Documentation](#documentation) · [Limitations and Future Work](#limitations-and-future-work)

## Key Features

- **Listing vocabulary and normalization** — A domain taxonomy and offline cleaning pipeline standardize abbreviations, prices, area measurements, and formatting.
- **Named entities and listing signals** — Rules locate bedroom, bathroom, floor area, price, and amenity spans in the original text. Signal extraction combines remarks with structured fields and preserves unknown values.
- **Query interpretation** — A parser extracts property constraints. A classifier distinguishes browsing, researching, and high-intent inquiries and flags low confidence.
- **Text retrieval** — Sentence Transformers and FAISS rank by meaning. BM25 ranks by keyword overlap. Streamlit shows both rankings side by side.
- **Structured search and answerability** — The API checks whether the requested constraints are supported, generates parameterized SQL using fixed column mappings, then checks the returned rows.
- **Summaries and review** — Lead-2, extractive, and Hybrid summaries support comparison. The UI shows source evidence, conflict warnings, and Fair Housing screening findings with severity and text offsets.
- **Product interface** — Streamlit calls ten FastAPI endpoints and tracks session activity, latency, cache hits, failures, and optional usefulness feedback.

## System Architecture

```mermaid
flowchart TD
    UI["Streamlit interface"] <-->|HTTP| API["FastAPI · Validation, cache, rate limits"]
    API -->|/search| Text["Text ranking"]
    API -->|/search/structured| Query["Parse filters and classify intent"]
    API --> Review["Listing analysis and Fair Housing review"]
    Text --> Semantic["MiniLM + FAISS"]
    Text --> BM25["BM25"]
    Semantic --> Corpus[("Frozen corpus of 1,000 remarks")]
    BM25 --> Corpus
    Semantic -.-> Vectors["Model cache and vector index"]
    Query -.-> Intent["Intent model and city vocabulary"]
    Query --> Gate["Answerability and schema checks"]
    Gate --> SQL["Parameterized SELECT"]
    SQL --> DB[("MySQL · rets_property")]
    DB --> Validate["Check returned constraints"]
    Validate --> Summary["Summary, evidence, conflicts"]
    Review --> Summary
    Review --> Extract["Entities, signals and screening"]
```

Dotted arrows show local model dependencies. FastAPI verifies them at startup. Streamlit accesses models and data only through the API.

| Search path | Data and behavior | MySQL required |
| --- | --- | --- |
| `/search` | Ranks a fixed 1,000-listing corpus by cosine similarity or BM25. Parsed filters are informational (`structured_filters_enforced: false`). | No |
| `/search/structured` | Enforces supported city, price, bedroom, bathroom, and private-pool predicates. Returns a bounded page with evidence or a reason for rejection. | Yes, for retrieval |

The paths run independently. Structured search applies no semantic ranking, and an unavailable database never triggers a fallback to text results.

## Technology Stack

| Layer | Technologies |
| --- | --- |
| NLP and machine learning | Python 3.11, regex, NLTK, pandas, scikit-learn, PyTorch, Sentence Transformers (`all-MiniLM-L6-v2`), FAISS CPU, rank-bm25 |
| Backend | FastAPI, Pydantic 2, Uvicorn, AnyIO, OpenAPI |
| Frontend | Streamlit, HTTPX |
| Database | MySQL, mysql-connector-python |
| Deployment | Docker, Docker Compose, Linux ARM64 API image |
| Testing | pytest, unittest, HTTPX, coverage.py |

## 12-Week Project Roadmap

| Week and topic | Main implementation | Key deliverable | Verified result |
| --- | --- | --- | --- |
| 1 · Domain vocabulary | Curate terms from listing remarks | [Taxonomy builder](scripts/taxonomy_builder.py) and sample queries | 211 terms in 8 categories, 60 queries |
| 2 · Text preparation | Profile and normalize 1,000 remarks | [Cleaning pipeline](scripts/text_cleaning.py) and before/after examples | 7 operations, 40 abbreviation mappings, 43 tests passed |
| 3 · Named entities | Match numeric facts and amenities | [Span extractor and evaluation](docs/week3_regex_development.md) | 5 labels, 37.8% F1 on the teammate test |
| 4 · Query parsing | Map natural language to typed filters | [Parser and SQL generator](docs/week4_query_parser.md) | 50/50 exact matches on curated examples |
| 5 · Retrieval | Compare vector and keyword rankings | [Search evaluation](docs/week5_evaluation.md) | 384-dimensional index, 1,000 searchable listings |
| 6 · Listing signals | Combine structured fields and remarks in batches | [Signal export and holdout report](docs/week6_final_report.md) | 55,212 eligible rows processed, 0 extraction failures |
| 7 · Query intent | Train logistic regression on TF-IDF features | [Three-class model comparison](docs/week7_evaluation.md) | 210 labeled queries, 92.86% selected-model holdout accuracy |
| 8 · Summaries and answerability | Tie summaries to evidence and validate search constraints | [Summary comparison](docs/week8_public_summary.md) and [answerability checks](docs/week8_answerability.md) | 3 methods, 15 offline search demonstrations |
| 9 · Fair Housing | Detect contextual restrictions and assign severity | [Version 1.2 screening evaluation](docs/week9_generalization.md) | 26 of 33 positives detected on fresh synthetic cases |
| 10 · API | Serve shared models with caching and rate limits | [FastAPI and Docker guide](docs/week10_api.md) | 10 routes, 12 local/container parity checks passed |
| 11 · Product | Connect search, review, and session analytics | [Streamlit run guide](docs/week11_streamlit.md) | 207 tests passed in the Week 11 run, separate manual MySQL verification |
| 12 · Technical evaluation | Consolidate evidence and measure coverage | [Evidence package](docs/final_project_evidence.md) and [coverage report](docs/week12_test_coverage.md) | 834 tests passed, 67.41% project-wide statement coverage |

## Evaluation Results

The [final evidence package](docs/final_project_evidence.md) details each target and dataset. [Testing and Reliability](#testing-and-reliability) covers the final suite.

### Extraction, parsing, and screening

| Task | Evaluation scope | Result | Target assessment |
| --- | --- | --- | --- |
| Taxonomy coverage | 1,000 sampled remarks | 994 contained a taxonomy term (99.40%) | Met 30% target for substring coverage. |
| Entity extraction | 30 AI-reviewed development records | Precision 86.7%, recall 60.3%, F1 71.1% | Development only |
| Entity extraction | 21 teammate-provided test records, exact span and label | Precision 25.9%, recall 69.7%, F1 37.8% | Missed 85% F1. Separate local test pending verification (10/30 complete). |
| Query parsing | 50 curated debugging queries | 100% exact filter matches | Above 90% on this set. Performance on the original 60 queries remains unverified. |
| Structured signals | 100-listing LLM-reviewed holdout | 97.2% agreement on scorable fields | Met 90% on provisional labels. Unknown flags excluded. |
| Free-text signals | Same holdout | Strict micro-F1 64.7%, canonical labels 65.5% | Both missed 75% |
| Fair Housing v1.2 | 53 synthetic cases created after the rules were frozen | Precision 100%, recall 78.79%, 7 missed positives | Exceeded 80% precision. Missed 100% recall. The same AI agent wrote the rules and cases. |

### Semantic versus keyword retrieval

| Method | Precision@5 | NDCG@5 |
| --- | ---: | ---: |
| MiniLM + FAISS | 0.4800 | **0.9073** |
| BM25 | **0.6000** | 0.8772 |

The [ranking study](docs/week5_evaluation.md) used 50 AI judgments across five queries. BM25 returned more top-grade matches. Semantic search scored higher when rank and partial relevance counted. This small sample cannot establish a consistent winner.

### Intent classification and summarization

| Intent model | Original holdout, 42 queries · accuracy / macro-F1 | Synthetic stress set, 21 queries · accuracy / macro-F1 |
| --- | ---: | ---: |
| Word TF-IDF + logistic regression | **95.24% / 95.14%** | 76.19% / 75.32% |
| Word + character TF-IDF + logistic regression (selected) | 92.86% / 92.77% | **80.95% / 80.56%** |

Both models exceeded the 80% holdout accuracy target. The selected model scored higher on synthetic wording variations. Both sets informed selection, so independent validation remains open.

| Summary method | Development ROUGE-L F1 | Held-out ROUGE-L F1 |
| --- | ---: | ---: |
| Lead-2 | 0.2027 | 0.2340 |
| Extractive | 0.2478 | 0.2400 |
| Hybrid | **0.4190** | **0.3689** |

Hybrid led both splits but **missed the held-out target of ROUGE-L > 0.4**. Each split used 30 references. The project author reviewed AI-assisted test references. ROUGE-L measures text overlap. AI ratings covered 20 summaries, with independent human review still pending.

### Local performance and integration

| Measurement | Scope | Observed result |
| --- | --- | --- |
| [Offline semantic retrieval](docs/week5_evaluation.md) | Temporary 10,000-listing index, 10 warm-ups and 100 timed top-5 searches | Median 4.343 ms, p95 4.693 ms including embedding and result assembly. Met the 100 ms target for this workload. |
| [FastAPI cache](docs/week10_final_report.md) | Local sequential HTTP, 20 samples per pass | Semantic median 16.935 ms MISS / 2.745 ms HIT. Hybrid summary 4.846 ms MISS / 2.760 ms HIT. |
| [Manual MySQL search](docs/week11_streamlit.md) | One structured query on December 16, 2026 | 236.43 ms API latency, 276.05 ms complete query workflow |
| [Session dashboard](docs/week11_verification.json) | Same manual Streamlit session | 11 API calls across 7 endpoints, 0 failures, 1 useful vote |

The timings cover different workloads. Production latency and user satisfaction remain unmeasured.

## Getting Started

Run commands from the repository root. **A fresh clone needs authorized runtime assets.** Text search and standalone analysis work without MySQL.

### 1. Set up Python

Reuse `.venv/idx-nlp-api` if already provisioned. For a new Python 3.11 environment on macOS ARM64, use the verified API and UI lockfiles.

```sh
python3.11 -m venv --copies .venv/idx-nlp-api
.venv/idx-nlp-api/bin/python -m pip install -r requirements-api-lock.txt
.venv/idx-nlp-api/bin/python -m pip install -r requirements-ui-lock.txt
.venv/idx-nlp-api/bin/python -m pip check
```

Keep the legacy `requirements.txt` environment separate. Its spaCy dependency requires Pydantic 1, while the API uses Pydantic 2. See [environment and dependencies](docs/week10_api.md#environment-and-dependencies) for platform details.

### 2. Check the model and data artifacts

Match the files and hashes in the [artifact manifest](api/artifact_manifest.json). The API uses local resources only. Startup skips downloads, training, and index generation.

| Location | Required resources |
| --- | --- |
| `data/processed/` | `taxonomy.json`, `valid_cities.txt`, `week5_listings.csv` |
| `data/models/` | `week5_embeddings.npy`, `week5_faiss.index`, `week7_intent_classifier_hybrid.joblib` |
| Hugging Face Hub cache | `sentence-transformers/all-MiniLM-L6-v2` snapshot and `refs/main` matching the manifest revision |
| NLTK data directory | Matching English Punkt resource at `tokenizers/punkt/PY3/english.pickle` |

Use trusted copies. Missing or mismatched resources can disable individual capabilities.

### 3. Start FastAPI in one mode

**Without MySQL** — Start text search and standalone NLP services.

```sh
API_ENABLE_DATABASE=false API_REQUIRE_DATABASE=false \
  .venv/idx-nlp-api/bin/python -m uvicorn api.main:create_app \
  --factory --host 127.0.0.1 --port 8000 --workers 1 \
  --no-access-log --no-proxy-headers
```

**With MySQL** — Structured retrieval requires a populated `rets_property` table and an authorized read-only account. The verified local setup used `idx-mysql-local` on port 3306. Supply `IDX_MYSQL_HOST`, `IDX_MYSQL_PORT`, `IDX_MYSQL_DATABASE`, `IDX_MYSQL_USER`, and `IDX_MYSQL_PASSWORD` through the runtime environment. The API does not load `.env` automatically.

Check the [required columns and readiness probe](docs/week10_api.md#database-configuration-and-readiness). Stop any existing API on port 8000 before switching modes.

```sh
API_ENABLE_DATABASE=true API_REQUIRE_DATABASE=true \
  .venv/idx-nlp-api/bin/python -m uvicorn api.main:create_app \
  --factory --host 127.0.0.1 --port 8000 --workers 1 \
  --no-access-log --no-proxy-headers
```

Check [liveness](http://127.0.0.1:8000/health) and [capability readiness](http://127.0.0.1:8000/ready), then try [Swagger UI](http://127.0.0.1:8000/docs) or inspect the [OpenAPI schema](http://127.0.0.1:8000/openapi.json).

### 4. Start Streamlit

In a second terminal, run the launcher from the repository root so the local Streamlit configuration applies.

```sh
.venv/idx-nlp-api/bin/python -m streamlit run streamlit_app.py
```

Open [Streamlit](http://127.0.0.1:8501). The UI connects to `http://127.0.0.1:8000` by default. Set `IDX_API_BASE_URL` to change the upstream API. After changing database settings, restart FastAPI and select **Refresh service status** in the UI.

### Docker deployment

The [Compose configuration](compose.api.yaml) runs the **API only** on Linux ARM64 with MySQL disabled. It uses port 8000, so stop the host API first. With Docker running and the assets above available, prepare a private bundle for the read-only mount. Adjust the two cache paths if needed.

```sh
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

Run Streamlit on the host as above. To stop the API, run `docker compose --env-file /dev/null -f compose.api.yaml down --timeout 30` in the same shell. See the [Docker guide](docs/week10_api.md#docker-startup) for asset handling and verification.

## Product Demo

Follow the [four-minute walkthrough](docs/week11_streamlit.md#four-minute-presentation-walkthrough) using an authorized local session.

1. **Compare rankings.** In **Search & compare**, choose **Compare semantic + keyword** and enter “A home with a private pool and space for entertaining.” Inspect intent and parsed filters. Compare ranks because cosine and BM25 scores use different scales.
2. **Enforce constraints.** When **Structured search available** appears, choose **Structured filters (MySQL)** and submit “3 bed 2 bath under 700k in Irvine.” The manual run returned one match satisfying all four constraints. Results depend on the current database.
3. **Inspect evidence.** Open a result and compare the summary with its supporting fields and remarks. Review conflict warnings. Source support is checked automatically. Human verification remains separate.
4. **Try Listing studio.** Paste the synthetic example “A 3 bedroom home has 2 bathrooms. Enjoy a covered patio. No children.” Compare summary methods, review extracted facts, and inspect the screening flag on the final sentence.
5. **Review Session metrics.** Repeat a search, submit a usefulness vote, and inspect API calls, cache hits, failures, and workflow time. One query can trigger several API requests.

## API Reference

See the [API contracts](docs/week10_api.md#endpoint-contracts) for schemas and the [route definitions](api/routes.py) for implementation.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/search` | Rank frozen remarks by `semantic` or `bm25` for a query and `top_k`. |
| POST | `/search/structured` | Validate constraints, query MySQL, and return checked summaries or a reason for rejection. |
| POST | `/parse-query` | Extract filters and assess answerability without executing SQL. |
| POST | `/classify-intent` | Return the intent label, probabilities, and low-confidence flag. |
| POST | `/extract-entities` | Locate named property facts with exact text offsets. |
| POST | `/extract-signals` | Derive amenities, condition, and nullable flags from a listing. |
| POST | `/summarize` | Generate a summary with source evidence and conflict warnings. |
| POST | `/check-compliance` | Screen remarks for Fair Housing risks and return findings and severity. |
| GET | `/health` | Check process liveness. |
| GET | `/ready` | Check model, service, and database readiness. |

## Testing and Reliability

The [Week 12 offline suite](docs/week12_test_coverage.md) collected 840 tests on December 16, 2026. **834 passed, 0 failed, 0 errors, 4 skipped, 2 deselected.** Two live MySQL checks and two live HTTP UI checks were skipped. Two summary-generation tests were deselected to preserve frozen outputs.

| Coverage scope | Modules | Statement coverage | Combined statement and branch coverage |
| --- | ---: | ---: | ---: |
| Project-wide | 85 | **67.41%** | 66.89% |
| Production runtime subtotal | 40 | **92.41%** | 90.95% |
| NLP and batch processing | 20 | 90.19% | 89.53% |
| API | 12 | 96.25% | 94.64% |
| UI and launcher | 5 | 95.13% | 91.92% |

**Project-wide coverage missed the 70% target.** The runtime subtotal covers NLP and batch processing, the API, the UI and launcher, and three deployment helpers. The project-wide denominator also includes 45 preparation, training, evaluation, and deployment tools. See the [coverage configuration and reproduction commands](docs/week12_test_coverage.md#reproduction).

The API uses a bounded in-memory cache with a 300-second lifetime and admits 10 requests per IP per rolling second, including cache hits. [Local Docker checks](docs/week10_final_report.md) covered all ten routes and 12 parity scenarios. Live and manual checks contributed no offline coverage.

## Repository Structure

```text
.
├── api/                    FastAPI factory, routes, schemas, and services
├── ui/                     Streamlit views, HTTP client, and workflows
├── streamlit_app.py        UI entry point
├── scripts/                NLP components, data preparation, and evaluation
├── data/                   Processed inputs, annotations, and model artifacts
├── notebooks/              Initial data exploration
├── tests/                  NLP, API, UI, and integration tests
├── deploy/                 Asset preparation and container runtime helpers
├── Dockerfile              API image
├── compose.api.yaml        Local API deployment
├── requirements*.txt       Python dependencies and platform-specific locks
└── docs/                   Technical guides, evaluation, and verification
```

## Documentation

| Topic | References |
| --- | --- |
| Final evidence | [Project evidence and original targets](docs/final_project_evidence.md) · [Test coverage](docs/week12_test_coverage.md) |
| Data and language processing | [Week 1 taxonomy](scripts/taxonomy_builder.py) · [Week 2 normalization](scripts/text_cleaning.py) · [Week 3 entities](docs/week3_regex_development.md) · [Week 4 parsing](docs/week4_query_parser.md) |
| Search and classification | [Week 5 ranking](docs/week5_evaluation.md) · [Week 6 signals](docs/week6_final_report.md) · [Week 7 intent](docs/week7_evaluation.md) |
| Evidence and screening | [Week 8 summaries](docs/week8_public_summary.md) · [Answerability](docs/week8_answerability.md) · [Week 9 rules](docs/week9_compliance.md) · [Generalization](docs/week9_generalization.md) |
| Serving and product | [Week 10 API](docs/week10_api.md) · [Docker verification](docs/week10_final_report.md) · [Week 11 Streamlit and MySQL](docs/week11_streamlit.md#start-locally) · [Integration evidence](docs/week11_verification.json) |

## Limitations and Future Work

- **Retrieval scope.** Only 1,000 remarks are indexed. The larger signal export does not expand text search. A future system could rank authorized MySQL candidates semantically, refresh the index, and measure relevance and latency at larger scale.
- **Constraint coverage.** The parser supports a limited set of fields and a single city. Proximity requests and requests to exclude every type of pool require additional data.
- **Model quality.** Expand independent human annotation for entities, free-text signals, ranking, and summaries. Re-evaluate intent on unseen user queries and screening on indirect language. Fair Housing flags require human review and provide no legal clearance.
- **Operations.** Only local deployment has been verified. The cache and rate limiter are process-local. Public hosting would require authentication, TLS, shared controls, monitoring, and load testing.
- **Data protection.** Use authorized MLS data and read-only database access. Keep credentials, raw remarks, listing identifiers, and private model bundles out of shared artifacts. Review data rights and redact demonstrations before distribution.
