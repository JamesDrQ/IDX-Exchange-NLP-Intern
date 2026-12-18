# IDX Exchange Real Estate Listing Intelligence System
# Final technical evidence and presentation handoff

Prepared December 16, 2026 from the Weeks 1–11 implementation at commit
`e330fe5`. This is a technical evidence package for a future 15–20 slide
presentation and 5–10 page report, not either final artifact. It contains
aggregate results and synthetic examples only. No listing identifiers, raw MLS
records, credentials, or private remarks are reproduced.

**Readiness:** local product integration is demonstrated, including the user's
manual MySQL verification. The final offline suite has **834 passed, 0 failed,
4 skipped, 2 deselected**. Project-wide coverage is **67.41% statements / 66.89%
including branches**, below 70%; the explicitly enumerated production runtime
subtotal is **92.41% / 90.95%**. Several model-quality targets remain unmet.
Cloud deployment, the recorded demo, slides, and final written report remain
outstanding. No production-readiness or universal accuracy claim is justified.

## 1. Project overview and business motivation

MLS listing descriptions contain valuable property information in inconsistent
free text: abbreviations, promotional wording, incomplete fields, ambiguous
measurements, and conflicting amenity claims. Buyers express preferences in
natural language, while traditional database queries require explicit columns
and operators. The system connects those interfaces by extracting property
facts, interpreting queries, ranking remarks, summarizing evidence, and screening
potentially discriminatory language.

The demonstrated value is a complete, inspectable local workflow: query
interpretation, two retrieval views, checked SQL filtering, summaries and source
evidence, and a product UI with session measurements. Business hypotheses are
reduced reading effort and better discovery of relevant wording. Conversion,
time savings, revenue impact, and real-user satisfaction improvements have not
been measured. Semantic retrieval did not uniformly outperform the keyword
baseline in the small available relevance evaluation.

## 2. Datasets, sizes, and evaluation provenance

| Dataset/artifact | Size and role | Provenance and limits |
| --- | --- | --- |
| Week 1 listing sample | 1,000 remarks; associated property fields | Local MLS-derived sample; selected for nonmissing remarks longer than 50 characters, not the full database or a representative user study. |
| Taxonomy | 211 terms across 8 categories | Reviewed domain vocabulary derived from listing-language candidates; coverage measures substring presence, not correct entity extraction. |
| Week 1 sample queries | 60 queries with intent labels | Used for early query work; not real search traffic. |
| Week 2 cleaned sample/profile | 1,000 rows | Profile records 0 null remarks, 0 HTML-containing rows, average remark length 1,319.301 characters, 6 price-`k` mentions, 0 price-`m` mentions, 156 sqft mentions. These are this sample's counts. |
| Week 3 annotation pool | 250 auto-labeled proposals; split 30 development / 30 local test / 190 remaining | Proposals are not 250 verified human annotations. Development reference is AI-reviewed; local test has only 10/30 human-verified records and cannot receive a strict final score. |
| Week 3 teammate test | 21 records carrying teammate `verified` status | Separate from the local 30-record split. Audit found incomplete amenity coverage, inconsistent boundaries, and genuine extractor errors. |
| Week 4 query evaluation | 50 curated queries; city dictionary has 972 entries | Queries were used during debugging; review table remains blank despite an older description calling them manually labeled. Treat as curated development labels, not independently verified generalization evidence. |
| Week 5 deployed text corpus | 1,000 unique IDs and remarks | Only ID and remarks are exposed by text retrieval; no separate verified price, address, photo or city fields. Longest remark: 3,788 characters. |
| Week 5 relevance labels | 50 query-result judgments across 5 queries, 2 methods, top 5 each | AI-generated grades 0/1/2, not human ground truth or full-corpus relevance judgments. |
| Week 5 latency corpus | 10,000 real listings | Separate temporary/in-memory benchmark index; did not replace the deployed 1,000-listing artifacts. |
| Week 6 batch export | 55,212 eligible source rows, 55,209 unique nonempty IDs | 321 rows lack remarks; 3 duplicate IDs have identical exported rows. Query excluded null IDs, so this is not a count of every possible table row. |
| Week 6 final holdout | 100 listings | LLM-reviewed labels, not independently human-verified. Used for error analysis and now diagnostic. Development sample size is not specified in the final aggregate report. |
| Week 7 intent corpus | 210: browsing 73, researching 67, high-intent inquiry 70 | 60 Week 4-source queries and 150 synthetic queries; report says labels reviewed/approved. Source style is confounded with class: all Week 4-source queries are browsing. |
| Week 7 partitions | 168 training, 42 original holdout; separate 21-query wording stress set | Stratified 80/20, seed 42; five-fold CV on training only. Holdout and stress set informed model selection, so neither remains untouched final validation. |
| Week 8 summary sample | 100 listings, split 70 development / 30 test; 30 evaluated references in each split | Preparation recorded 55,212 source rows, 321 missing-data exclusions and 304 duplicate-group removals, leaving 54,587 eligible groups. Deduplication differs from Week 6's exact-ID export checks. |
| Week 8 references | 30 development, 30 test | Final report confirms development references as human-authored after earlier AI drafting; test references were source-only AI drafts reviewed by the user after model freeze. Not an independently human-authored benchmark. Earlier notes are stale; final report/public summary take precedence. |
| Week 8 quality ratings | 20 development Hybrid summaries, four dimensions each | Codex/AI ratings accepted by the user as a replacement for unavailable teammates. They are not human teammate ratings. |
| Week 9 evaluation stages | Original 62, earlier development 39, old holdout 42, new development 36, fresh test 53 | All AI-authored synthetic examples. Fresh 53 were sealed after v1.2 code freeze, but authored by the same agent; temporal separation is not independent authorship. |
| Week 11 manual session | One reported structured query; dashboard 11 calls over 7 endpoints | User-reported local observation, distinct from automated tests and offline model evaluation. |

Sources: [S1–S12] below. The source records remain private. Counts are not
interchangeable: 55,212 exported rows, 10,000 benchmark listings, and 1,000
deployed text-search listings describe different artifacts and experiments.

## 3. Actual architecture and data flow

```mermaid
flowchart TD
    UI[Streamlit product interface] --> HTTP[Week 10 FastAPI HTTP boundary]
    HTTP --> R[Semantic or BM25 text retrieval]
    R --> C[Frozen 1,000-listing remarks corpus]
    HTTP --> Q[Query parser and intent classifier]
    Q --> A[Pre-query answerability and schema checks]
    A --> SQL[Parameterized SQL with bounded stable results]
    SQL --> DB[MySQL rets_property]
    DB --> P[Post-query constraint and evidence checks]
    P --> S[Deterministic listing summary and evidence]
    HTTP --> E[Entity and signal extraction]
    HTTP --> S
    HTTP --> F[Fair Housing language screen]
    R --> UI
    S --> UI
    E --> UI
    F --> UI
```

**These are separate retrieval paths.** `/search` ranks text by semantic
similarity or BM25 and explicitly returns `structured_filters_enforced:false`.
`/search/structured` enforces supported MySQL predicates, then validates returned
fields and generates summaries. It does not apply semantic ranking to filtered
SQL candidates. There is no hybrid filtered semantic retrieval, automatic fallback
between the two paths, or complete address/photo search-card schema.

The UI compares semantic and BM25 results, calls parsing/intent endpoints to
explain a query, and requests summary/entity/signal/compliance analysis when a
listing is opened. It loads no NLP models or datasets itself. The API factory's
lifespan initializes shared components once, verifies frozen artifacts, and
forces Hugging Face cache-only loading. Blocking work runs in a bounded worker
pool with component locks. Readiness distinguishes independent NLP capabilities
from optional or required database access.

The SQL path is `Week7SearchPipeline` analysis → `AnswerabilityChecker` →
`SQLGenerator` → lazy `MySQLExecutor` → post-query checks → `ListingSummarizer`.
The original Week 4 generator has inclusive price bounds; the Week 8 wrapper
preserves strict `<`/`>` for under/over language. Values and limit are bound
parameters; ordering is stable and the default page is 20 rows plus one probe
row to determine `has_more`. This is a bounded page, not a total match count.

Week 1–2 preparation is offline. Do not describe the runtime as a mandatory
chain that normalizes every input before every operation: span extraction and
screening preserve original text so their Unicode offsets remain meaningful.

### API contracts and data schemas

| Route | Essential request | Essential response and interpretation |
| --- | --- | --- |
| `POST /search` | `query`, `top_k` 1–100, `method` semantic/bm25 | Ranked ID/remarks plus cosine similarity or BM25 score; corpus size/fingerprints; no enforced structured filters. |
| `POST /search/structured` | `query`, summary method | Filters, intent, pre/post checks, status/reason, bounded summaries/evidence, `has_more`. Requires MySQL for supported retrieval. |
| `POST /parse-query` | `query` | Normalized query, filters, validation errors, pre-query answerability; no DB execution. |
| `POST /classify-intent` | `query` | Three-class label, confidence, probabilities and low-confidence flag. |
| `POST /extract-entities` | `text` | Exact spans and values for bedroom, bathroom, sqft, price and amenity entities. |
| `POST /extract-signals` | `listing` | Entities, amenities, nullable boolean flags, keyword groups, condition. Unknown is not false. |
| `POST /summarize` | Remarks, optional source fields, method and 2/3 sentence budget | Summary/availability, evidence, conflicts, optional Hybrid evidence; budget is not a promise of sentence count. Lead-2 takes two. |
| `POST /check-compliance` | `text` | Ready/review-required/blocked screening status, severity, findings, offsets, review/publication flags, rule version. No publication occurs. |
| `GET /health` | None | Process liveness. |
| `GET /ready` | None | Individual capability and database readiness/requiredness. |

`PropertyFilters` contains nullable city, price min/max, bedroom min/max,
bathroom min/max and pool. Principal SQL columns are `L_City`, `L_SystemPrice`,
`L_Keyword2`, `LM_Dec_3`, `PoolPrivateYN` and `PoolFeatures`; identity/remarks
use `id`, `L_ListingID`, `L_Remarks`. Summary requests also accept explicit
bedroom/bathroom/price/city aliases. Unknown source keys are rejected.

Pydantic contracts reject unknown fields, inappropriate numeric coercions,
negative/nonfinite values and oversized input. Queries are at most 2,000
characters; extraction/compliance text and remarks are at most 20,000; body
limit defaults to 256 KiB. Entity/finding offsets use Unicode code points with
exclusive end, not UTF-8 byte or browser UTF-16 offsets. Evidence explicitly
carries `human_verified:false` and source-support status. Errors expose safe
codes and server request IDs; validation errors are 422, excessive traffic 429,
and unavailable dependencies/overload 503. Unsupported domain requests can be
HTTP 200 with a rejection reason rather than a transport failure. [S4,S8,S10]

## 4. Weekly implementation summary

| Week | Implemented contribution | Concrete boundary |
| --- | --- | --- |
| 1 | Domain taxonomy, sample extraction, exploration notebook and coverage checks | Vocabulary presence does not establish extraction correctness. |
| 2 | Seven normalization operations, abbreviation expansion, profiling and cleaned outputs | Cleaning is deterministic and separately tested; original-span tasks retain original text. |
| 3 | Regex numeric entities, taxonomy amenities, span annotation/review workflow and strict evaluator | No trained spaCy NER model; incomplete independent annotation and low exact-span test F1. |
| 4 | Regex query parser, typed filters, schema validator, city vocabulary, parameterized SQL | Single-city and limited attributes; negative pool recognized by parser but deliberately not executable as absence. |
| 5 | MiniLM embeddings, exact FAISS index, BM25 baseline, relevance comparison and latency benchmark | Only 1,000 listings deployed; temporary 10,000-listing timing is separate. |
| 6 | Full-record signal extraction and bounded, atomic JSONL batch export | Structured flags and free-text labels have different accuracy and provenance. |
| 7 | Word/character TF-IDF logistic-regression intent model and parser integration | Language intent, not CRM conversion or verified buyer readiness. |
| 8 | Lead-2, evidence-aware extractive and deterministic Hybrid summaries; answerability/SQL wrapper | No BART/T5 fine-tuning; below-target held-out ROUGE and substituted AI quality ratings. |
| 9 | Frozen v1.2 contextual rule library, offsets, severity and submission-gate example | Screening aid with missed indirect violations, not legal certification. |
| 10 | Typed HTTP API, lifespan/dependency management, cache, limiter, safe errors/logs, Docker packaging | Process-local controls and ARM64 local validation; no cloud/auth/TLS production deployment. |
| 11 | HTTP-only Streamlit search comparison, details/studio, metrics and local MySQL demonstration | Structured filtering and semantic/BM25 remain separate; usefulness is session self-report. |

## 5. Algorithms, models, and libraries

- **Taxonomy/normalization:** NLTK unigram/bigram/trigram candidates followed by
  curated categories; regular expressions, Unicode NFKC, HTML unescaping/removal,
  price and area normalization, longest-first abbreviation mapping, punctuation
  and whitespace cleanup. Forty abbreviation mappings are present.
- **Entities/signals:** regex with exact original-text spans, vocabulary matching,
  numeric parsing and contextual/polarity rules. Signals combine remarks with
  explicit structured fields; missing database booleans stay unknown. There is
  no independent model estimating missing facts as verified source data.
- **Query interpretation:** regex constraints plus a 972-city vocabulary,
  deterministic validation, fixed column/operator mappings and bound SQL values.
  Pre-query coverage checking rejects unconsumed constraints instead of silently
  dropping them. Post-query checks verify the requested fields and predicates.
- **Semantic search:** `all-MiniLM-L6-v2`, 384-dimensional normalized vectors,
  FAISS `IndexFlatIP`; normalized inner product is cosine similarity. Exact
  search is simple and reproducible but scales linearly with indexed rows.
- **Keyword search:** `rank_bm25.BM25Okapi` on lowercase alphanumeric tokens.
  BM25 scores and cosine scores are not comparable probabilities. The UI omits
  BM25 zero-score padding instead of presenting it as lexical matches.
- **Intent:** baseline word TF-IDF unigrams/bigrams plus logistic regression;
  selected Hybrid adds character 3–5-grams via scikit-learn pipelines. Features
  fit on training data only. Confidence threshold 0.60 is heuristic and uncalibrated.
- **Summaries:** NLTK Punkt segmentation; extractive sentence scoring by supported
  facts/features, position and redundancy with original-order restoration;
  deterministic Hybrid factual lead plus selected evidence-bearing phrases.
  Negation, planned construction and conflicts are handled conservatively but
  imperfectly. “Hybrid summary” and “Hybrid intent” do not mean hybrid retrieval.
- **Compliance:** configurable regex/context rules across seven protected
  categories, local negation/rescission handling, exact spans, and severity gates.
  v1.2 composes resident/eligibility/exclusion frames rather than storing complete
  test sentences as rules. Legal rules were not newly assessed in this handoff.
- **Serving/product:** Python 3.11; FastAPI 0.142.4, Pydantic 2.13.5, Uvicorn 0.54.0,
  AnyIO workers, HTTPX 0.28.1, Streamlit 1.55.0/Tornado. Verified model/runtime
  packages include NumPy 1.26.4, pandas 2.0.3, NLTK 3.8.1, scikit-learn 1.9.1,
  Sentence Transformers 6.2.0, PyTorch 2.14.1, FAISS 1.14.3 and MySQL connector
  8.0.33. Platform-specific locks govern reproducibility. [S1–S11,S14]

## 6. Consolidated metrics and original targets

Targets come from the original project brief [S0]. “Met” is limited to the
stated scope; development success is not independent test success. “No numeric
target” means the brief required a capability/comparison, not an invented cutoff.

### Weeks 1–4

| Metric | Verified result and evaluation scope | Original target | Target disposition | Source |
| --- | --- | --- | --- | --- |
| W1 taxonomy size/categories | 211 terms, 8 categories | 200+ terms, 8 categories | Met | S1 |
| W1 sample/query size | 1,000 remarks, 60 labeled queries | 500–1,000 remarks, 50+ queries | Met for counts | S1 |
| W1 taxonomy coverage | 994/1,000 = 99.40%; lowercase substring presence on sample, also saved in notebook | At least 30% | Met for lexical coverage only | S1 |
| W2 normalization/mappings | 7 operations, 40 abbreviation mappings | 6+ operations, 30+ mappings | Met | S2 |
| W2 tests/profile | 43 existing tests passed in final run; 1,000-row profile and cleaned sample | 40+ cases; profiling and before/after outputs | Met for tested cases/artifacts | S2,S12 |
| W3 original development | P 72.5%, R 42.8%, F1 53.9%; 314 TP / 119 FP / 419 FN | Test F1 at least 85% | Development diagnostic, not target test | S3 |
| W3 revised development | P 86.7%, R 60.3%, F1 71.1%; 442 TP / 68 FP / 291 FN, 30 AI-reviewed records with documented in-memory exclusions | Test F1 at least 85% | Not a qualifying test; below threshold anyway | S3 |
| W3 teammate test | P 25.9146%, R 69.6721%, F1 37.7778%; 85 TP / 243 FP / 37 FN, 21 records | Test F1 at least 85% | Not met; annotation limitations do not erase result | S3 |
| W3 local held-out test | 10/30 verified; strict score unavailable because 20 remain unverified | Test F1 at least 85%; 200–300 labeled remarks | Test target not demonstrated; 250 proposals are not a verified gold corpus | S3 |
| W4 parsing | 50/50 exact matches = 100%; each of city/price/beds/baths/pool also 50/50 | At least 90% on Week 1 sample queries | Met on curated debugging set only; exact requested 60-query Week 1/generalization claim not established | S4 |
| W4 supported patterns/tests | Documented price, exact/min/max/range bed/bath, city and positive/negative pool forms; 50 evaluation examples and parameterized regression tests | 20+ patterns, 50+ examples | Example-count requirement met; no standardized independent pattern-count or coverage metric is recorded | S4 |
| W4 SQL safety | Fixed table/column mappings, bound values, schema checks, tested injection/invalid-value rejection | Parameterized SQL; injection protection | Implemented and regression-tested, not a comprehensive security certification | S4,S12 |

### Weeks 5–7

| Metric | Verified result and evaluation scope | Original target | Target disposition | Source |
| --- | --- | --- | --- | --- |
| W5 relevance | Semantic P@5 0.4800 / NDCG@5 0.9073; BM25 0.6000 / 0.8772, macro mean over 5 queries and 50 AI judgments | Comparison on 50 query-result pairs; no precision/NDCG cutoff | Comparison completed; semantic loses precision by 0.12 and gains NDCG by 0.0301 | S5 |
| W5 FAISS latency | 10,000 listings, 10 warm-ups + 100 searches: median 0.088 ms, mean 0.088, p95 0.092; query embedding excluded | Under 100 ms for 10k listings | Met for recorded workload | S5 |
| W5 end-to-end retrieval latency | Same benchmark: median 4.343 ms, mean 4.275, p95 4.693; embedding, retrieval and assembly included | Under 100 ms for 10k listings | Met for recorded workload, not production guarantee | S5 |
| W5 deployment corpus | 1,000 rows, 384-D vectors | Embeddings for all listing remarks | Not fulfilled for entire 55k+ source; temporary 10k benchmark is not deployed full-corpus indexing | S5,S10,S11 |
| W6 structured accuracy | Development 99.2%; final 100-record holdout 97.2%, agreement on scorable structured labels; unknown flags excluded | At least 90% structured-field accuracy | Numerically met on provisional LLM-reviewed labels | S6 |
| W6 free-text quality | Development strict micro-F1 90.6%; holdout strict 64.7%, canonical 65.5% | At least 75% free-text accuracy, operationalized as micro-F1 | Not met on holdout; canonical policy repairs 12 FP and 12 FN label instances without changing predictions | S6 |
| W6 processing | 55,212/55,212 valid extraction records, zero row failures; complete output schema on all rows | Process entire table and export signals | Completed for eligible non-null-ID rows; null-ID rows outside export scope | S6 |
| W7 training CV | 168 training records, 5 folds: baseline accuracy 96.42%, macro-F1 96.39% (std 1.18 pp); Hybrid 97.61%, 97.62% (std 2.23 pp) | Held-out accuracy at least 80% | CV diagnostic only, not the held-out target | S7 |
| W7 original holdout | 42 records: baseline accuracy 95.24%, macro-F1 95.14%, 2 errors; selected Hybrid 92.86%, 92.77%, 3 errors | At least 80% held-out accuracy | Numerically met, but selection used these results; independent final validation remains missing | S7 |
| W7 wording stress/generalization | 21 new synthetic queries: baseline accuracy 76.19%, macro-F1 75.32%; Hybrid 80.95%, 80.56% | No separate stress cutoff; 80% is original held-out target | Hybrid exceeds 80% on this small diagnostic set; not real-user generalization proof | S7 |
| W7 confidence | Baseline original holdout mean 0.6425; at 0.60 threshold, 28/28 high-confidence correct and 12/14 low-confidence correct | Return uncertainty/confidence; no calibration target | Output implemented; this analysis is baseline-only and must not be attributed to final Hybrid | S7 |

Week 5 P@5 treats only grade 2 as relevant. NDCG uses gain `2^grade − 1`, with
the ideal ordering calculated from the judged group, not a fully judged corpus.
The five-query study therefore cannot establish global ranking quality. Hardware,
OS/thread settings and snapshot date are missing from the historical latency
report. Week 6 accuracy and micro-F1 have different denominators and should not
be placed on an unlabeled common “accuracy” chart.

### Weeks 8–9

| Metric | Verified result and evaluation scope | Original target | Target disposition | Source |
| --- | --- | --- | --- | --- |
| W8 development ROUGE-L F1 | 30 references: Lead-2 0.202727, extractive 0.247798, Hybrid 0.419035 | Test score strictly greater than 0.4 | Hybrid clears threshold on development only | S8 |
| W8 frozen held-out ROUGE-L F1 | 30 references: Lead-2 0.233952, extractive 0.240042, Hybrid 0.368893 | Test score strictly greater than 0.4 | Not met by any method | S8 |
| W8 optimization | Hybrid development 0.330834 → 0.419035; 24/30 outputs improved, 6 declined | No independent improvement threshold | Development-only gain; no tuning after test evaluation | S8 |
| W8 qualitative ratings | 20 Hybrid development summaries: factual accuracy 4.40, completeness 3.35, readability 3.85, conciseness 4.75; overall 4.0875/5 | 20 summaries rated by human teammates | AI substitution accepted by user; original human-rating requirement not met | S8 |
| W8 evidence/answerability | Source evidence/conflict fields, pre/post checks, frozen artifact checks, 15 saved offline fixture demonstrations | Source-supported content and answerability explanations; no numeric accuracy target | Engineering capability verified; no independent factual-accuracy or answerability-generalization metric | S8,S12 |
| W9 old v1.1 holdout | 42 synthetic cases: P 94.74%, R 69.23%, severity accuracy 78.57%; TP18/FP1/TN15/FN8 | Precision >80%, recall 100% | Precision met, recall not met; now diagnostic data | S9 |
| W9 v1.2 development | Original 62, earlier 39, new 36 and old 42 diagnostic cases each report P/R/severity accuracy 100% | Same targets | Met on reused/development cases only, not independent validation | S9 |
| W9 controlled fresh-set baseline | v1.1 on same fresh 53: P 85.71%, R 36.36%, severity 56.60%; TP12/FP2/TN18/FN21 | Precision >80%, recall 100% | Precision met; recall not met | S9 |
| W9 frozen v1.2 fresh set | 53 cases: P 100%, R 78.79%, severity 86.79%; TP26/FP0/TN20/FN7 | Precision >80%, recall 100% | Precision met on sample; recall target not met | S9 |
| W9 fresh direct/indirect recall | v1.2 direct 7/7 = 100%; indirect 13/18 = 72.22%; baseline indirect 2/18 = 11.11% | No separate subgroup target; overall recall 100% | Direct subset passes; broad recall remains below target | S9 |

ROUGE is macro per-document longest-common-subsequence F1 after Unicode NFKC,
casefold and alphanumeric tokenization, without stemming. It is ROUGE-L, not
ROUGE-Lsum, and not factual accuracy. Hybrid's held-out gain over Lead-2 is
0.134941 absolute (57.68% relative) while its development-to-test decline is
0.050141. Do not hide the missed 0.4 threshold behind the relative gain.

Compliance positives are error/warning and negatives are none/info. Seven
remaining fresh-set false negatives include indirect household, religious,
caregiver and national-origin eligibility language and coded preferences.
Zero observed false positives does not mean zero future false positives. The
controlled v1.1/v1.2 comparison uses the same fresh 53 cases; comparing old
42-case recall directly with fresh-set recall would confound data and model.

### Weeks 10–12 engineering and measurements

| Metric | Verified result and evaluation scope | Original target | Target disposition | Source |
| --- | --- | --- | --- | --- |
| W10 API surface | 10 typed endpoints plus existing OpenAPI/Swagger | 8+ endpoints and named core routes | Met | S10 |
| W10 cache | Bounded TTL/LRU, 300 s, 1,024 entries, 32 MiB total, 1 MiB per entry; response/version keys, observed MISS/HIT | Redis or in-memory caching | Met with process-local memory cache | S10 |
| W10 limiter | Rolling window: 10 admissions per IP per second, including cached calls; 429 with Retry-After, explicit trusted-proxy policy | 10 requests/sec/IP | Implemented and tested | S10 |
| W10 local cache timings | 20 sequential samples/pass: semantic median 16.935 ms MISS / 2.745 ms HIT; Hybrid summary 4.846 / 2.760 ms | No numeric latency target for API | Local measurements only | S10 |
| W10 Docker | Linux ARM64 image built; 58 locked packages, non-root UID 10001, read-only assets/root, one worker; all 10 routes and 12 parity cases passed at tolerance 1e-6 | Docker API deployment artifact | Met locally; cloud not demonstrated | S10 |
| W10 Docker operational timing | Healthy in 10.754 s; 30 cached calls all 200/HIT, median 10.030 ms, p95 14.195; 30-call burst admitted 10 and rate-limited 20 | No production performance target | Bounded local test, not capacity guarantee | S10 |
| W10 historical tests | 170 API tests and 629 earlier regressions passed; four documented exclusions | Regression verification | Historical result, not final combined count | S10 |
| W11 product/test integration | Search comparison, summaries/details, studio, session dashboard; historical 207 tests including 2 live UI tests passed plus browser checks | End-to-end product demo, comparison and metrics | Local interface met; presentation video/hosting still missing | S11 |
| W11 manual MySQL query | User reported one match for “3 bed 2 bath under 700k in Irvine”: Irvine, 3 bedrooms, 2 bathrooms, $610,000; summary/evidence/conflict warnings shown | Filtered-results local demo; no quality score target | Verified for this manual scenario, not exhaustive DB coverage | S11 |
| W11 manual timings | Structured API 236.43 ms; complete query workflow 276.05 ms | No Week 11 numeric latency target | Single observed session, not benchmark; does not invalidate or equal W5's different workload | S11 |
| W11 manual metrics | Dashboard 11 calls across 7 endpoints, 0 failures, 1 useful response | Query volume, latency, satisfaction proxy | Demonstrated instrumentation; insufficient sample for user-study conclusions | S11 |
| W12 final suite | 834 passed, 0 failed/errors, 4 skipped, 2 deselected | Existing-suite verification | Executed offline suite passed with disclosed gaps | S12 |
| W12 project-wide coverage | Statements 67.41%; branches 65.37%; combined 66.89%, 85 modules | Aim for at least 70% | Not met project-wide | S12 |
| W12 production runtime subtotal | Statements 92.41%; branches 86.69%; combined 90.95%, 40 complete modules | At least 70% production coverage | Met for explicit runtime scope; not a replacement overall score | S12 |

## 7. Three strongest technical challenges

### A. Interpreting constraints without silently returning invalid results

The parser can recognize part of a request even when other language is unsupported.
Returning matches for the recognized subset would make an incomplete answer look
correct. The solution was pre-query coverage checking, explicit rejection
reasons, fixed/bound SQL, strict price handling in the integration wrapper,
and post-query validation against returned source fields. Unknown pool flags
are not proof that no pool exists. The trade-off is conservative rejection of
natural but unsupported phrases. Evidence: SQL/answerability regression tests,
the 15 fixture demos, and the later manually verified four-constraint MySQL query.

### B. Preserving factual scope and honest evaluation provenance

Descriptions mix whole-property counts with suite/garage measurements,
future construction, auction prices and promotional feature language. The
summary system attaches evidence and conflicts, prefers supported source facts,
and declines unsupported statements, while freeze manifests separate development
optimization from held-out scoring. Remaining failures include measurement scope,
price-role ambiguity and amenity qualifiers. Hybrid improves overlap but still
scores only 0.368893 on test; source evidence is not real-world verification.
Reference/AI-rating provenance and the missed target are retained rather than
relabeling development outcomes as final quality.

### C. Serving frozen artifacts in compatible, bounded runtimes

Legacy spaCy/Pydantic constraints and native inference concurrency made a single
unconstrained environment unsafe. The API uses an isolated Python 3.11 environment,
pinned versions, artifact checks, offline cache loading, bounded native threads,
shared-model locks and admission control. A native inference crash was addressed
by thread limits, not retraining. Linux packaging required the exact consumed
Punkt path and verified ARM64 wheels. Streamlit 1.55/Tornado avoids a reproduced
favicon/gzip incompatibility in the newer server with the frozen Starlette
version. Evidence: local/container inference parity, offline Docker initialization,
historical browser verification, and the current unchanged-code test suite.

## 8. Design decisions and trade-offs

| Decision | Benefit | Cost or boundary |
| --- | --- | --- |
| Rules for entities, constraints and compliance | Deterministic, inspectable, inexpensive | Limited paraphrase/context coverage and costly rule maintenance. |
| MiniLM with exact FAISS | Local semantic retrieval with reproducible artifacts | Linear scan, frozen sample, no live updates or metadata filtering. |
| Word+character intent model | Lightweight and tolerant of wording variation | Final model loses one extra case on original holdout; stress-set-based selection biases validation. |
| Deterministic Hybrid summaries | Evidence traceability without generative API dependency | Less natural/comprehensive text and below-target ROUGE; scope errors remain. |
| Separate retrieval modes | Honest distinction between similarity and enforced predicates | No single constrained semantic search flow promised by the brief's illustrative pseudocode. |
| Fail closed for unsupported constraints/unknown facts | Avoids silently dropping user requirements | Lower answer rate; no measured population-level answerability recall. |
| One worker and in-memory controls | Simple local deployment, one shared set of models | Cache/rate state is per process; scaling needs shared coordination and resource planning. |
| Session-only UI metrics | Small, inspectable demo instrumentation | Not persistent analytics, a user study, or production monitoring. |

## 9. Test coverage, verification, and reproducibility

The final run used `.venv/idx-nlp-api` with cache-only model loading and bounded
native threads. Only `coverage==7.13.1` was added; existing dependency versions
were preserved. No tests, models, application code or training pipelines changed.

| Component/scope | Passing tests where separable | Statement coverage | Branch coverage | Combined coverage |
| --- | ---: | ---: | ---: | ---: |
| Weeks 1–9/setup tests | 629 | Production NLP modules: 90.19% | 88.07% | 89.53% |
| API | 170 | 96.25% | 85.00% | 94.64% |
| UI plus thin launcher | 35 | 95.13% | 81.88% | 91.92% |
| Production runtime, 40 modules | Tests overlap components | 92.41% | 86.69% | 90.95% |
| Full runtime/tooling, 85 modules | 834 total | 67.41% | 65.37% | 66.89% |

The raw counts are 4,016/5,958 covered statements and 1,314/2,010 covered branch
destinations overall. No source lines are excluded. Unexecuted preparation,
training, evaluation and deployment utilities remain in the denominator. The
runtime subtotal includes complete mixed-purpose modules and lower-covered
helpers; it is a breakdown rather than a way to discard low scores.

Four skips: two existing MySQL tests and two opt-in live HTTP/UI tests. Credentials
were absent from this test process; the opt-in UI live suite targets a
database-disabled API, unlike the user's enabled manual setup. Two tests that
regenerate frozen summary predictions were deselected; their source modules
remain measured. Tests took 11.04 seconds and emitted one pre-existing telemetry
deprecation warning. The current suite does not repeat historical Docker or
browser verification, and does not supersede the separately attributed manual
MySQL session. Full commands, skip identities, denominators and all 85 per-module
results are in [the coverage report](week12_test_coverage.md).

### Environment and startup

Reuse the existing API/UI environment and local model/tokenizer caches. On a
separate compatible Python 3.11 host, create an environment and follow the
platform-specific lockfiles in the Week 10 guide. The macOS API lock and Linux
ARM64 lock are different artifacts; the legacy `requirements.txt` includes
spaCy 3.6 and should not be merged indiscriminately into Pydantic 2 serving.

```sh
# Existing environment; no training or embedding regeneration:
.venv/idx-nlp-api/bin/python -m pip install -r requirements-ui-lock.txt
.venv/idx-nlp-api/bin/python -m pip check

# MySQL settings must already be supplied through a secure runtime environment.
API_ENABLE_DATABASE=true API_REQUIRE_DATABASE=true \
  .venv/idx-nlp-api/bin/python -m uvicorn api.main:create_app \
  --factory --host 127.0.0.1 --port 8000 --workers 1 \
  --no-access-log --no-proxy-headers

# Separate terminal, from the repository root:
.venv/idx-nlp-api/bin/python -m streamlit run streamlit_app.py
```

MySQL variables are `IDX_MYSQL_HOST`, `IDX_MYSQL_PORT`, `IDX_MYSQL_USER`,
`IDX_MYSQL_PASSWORD`, `IDX_MYSQL_DATABASE`; existing MYSQL/DB aliases are accepted
by the API configuration helper. The API never automatically loads `.env` or
assumes a database account. The user verified existing container `idx-mysql-local`
on port 3306. Use an appropriately restricted account and the documented schema.
For a database-free run set both flags to false; independent NLP/text retrieval
can be ready while structured search is unavailable.

UI: `http://127.0.0.1:8501`; API Swagger: `http://127.0.0.1:8000/docs`.
`IDX_API_BASE_URL` configures the UI's upstream endpoint. Forms prevent accidental
resubmission; readiness refresh is session/on-demand, not continuous monitoring.

### Evaluation commands and artifact discipline

Existing entry points are `scripts.evaluate_week3_dev`,
`scripts.evaluate_week3_teammate_gold`, `scripts.evaluate_week3_test`,
`scripts.evaluate_week4`, `scripts.evaluate_week5`,
`scripts.evaluate_week6_gold`, `scripts.evaluate_week7_generalization`,
`scripts.evaluate_week8_rouge`, and `scripts.evaluate_week9`. Their reports and
data provenance, not rerun results, supply this handoff's model metrics.
For future authorized evaluation, follow each week-specific guide and use
separate output paths where supported. Do not rerun frozen prediction generation
or overwrite historical reports merely to prepare slides. The Week 3 local-test
evaluator must still block on incomplete human verification. `scripts/verify_week8_release.py`
is the documented saved-artifact integrity check rather than a model-quality run.

### Docker artifacts and verified scope

`Dockerfile`, `compose.api.yaml`, `requirements-api-linux-arm64.lock`,
`deploy/runtime-sources.json`, and the deploy helpers package the API. The verified
asset bundle contains 17 files totaling 95,168,810 bytes, mounted read-only rather
than baked into the image. Hugging Face/Punkt assets and frozen sources are
checked before startup. The image was initialized with networking disabled in
the historical offline check; the normal Compose bridge is not egress-isolated.

The documented sequence is `python -m deploy.prepare_assets --destination ...`
with existing cache/tokenizer paths, set `IDX_API_ASSETS` to that private bundle,
then `docker compose --env-file /dev/null -f compose.api.yaml build` and
`docker compose --env-file /dev/null -f compose.api.yaml up -d --wait`.
The exact reproducible bundle command is in the Week 10 guide. Do not run the
container and local API on the same host port simultaneously. The shipped Compose
configuration disables MySQL and packages only the API; it is not a containerized
full Streamlit+MySQL deployment or evidence of cloud hosting. No Docker rebuild
was performed for this handoff. [S10,S14]

## 10. Verified demonstration scenarios

1. **Text ranking comparison:** enter a property-feature query, show parsed
   filters/intent and semantic vs BM25 results, then open a summary and evidence.
   State that filters displayed by the parser are not enforced by these modes.
   Historical live HTTP and browser verification cover this flow.
2. **Local structured filtering:** show “Structured search available,” submit
   “3 bed 2 bath under 700k in Irvine,” and check all four constraints. The user's
   December 16 run returned one match with price $610,000 and displayed summary,
   source evidence and conflict warnings. Future database contents may differ.
   Use a privacy-safe view for recording; do not export raw records or identifiers.
3. **Unsupported request:** use a proximity requirement such as homes near a
   school. The existing API rejects unsupported constraint coverage before SQL.
   Historical database-disabled HTTP verification returned the domain rejection;
   this is successful refusal handling, not successful retrieval.
4. **Synthetic listing screening:** “A 3 bedroom home has 2 bathrooms. Enjoy a
   covered patio. No children.” The studio produces supported facts/summary and
   flags the resident restriction. This synthetic example does not expose MLS
   text and demonstrates screening, not a legal decision.
5. **Cache and session metrics:** repeat the same text-search request, inspect
   cache HIT behavior, record a usefulness vote, navigate to metrics, and explain
   the denominator. Historical verification covers feedback persistence and
   zero-score keyword handling; the manual dashboard's 11 calls/7 endpoints/
   zero failures/one useful response is one observed session.

For a five-minute presentation, allocate about one minute to scope and
architecture, two to retrieval/evidence, one to screening, and one to metrics
and limitations. Do not imply a performance comparison between the 10k offline
FAISS run and a single MySQL+UI session.

## 11. Production limitations and scaling considerations

- **Data rights and historical exposure:** historical reports identify committed
  credential exposure and previously tracked listing data. Rotation/remediation
  and redistribution approval are not evidenced here. No new secret/history
  audit was performed. These remain public-release blockers unless separately
  resolved; this package includes no secret values or source records.
- **Quality and provenance:** entity F1, free-text signal F1, held-out summary
  ROUGE and compliance recall miss targets. Several evaluations are small,
  synthetic, AI-reviewed, or reused during development. Real-user and independent
  annotations, confidence intervals and subgroup error analysis are missing.
- **Operational hardening:** no demonstrated public auth/TLS boundary, durable
  metrics, alerting, deployment rollback, distributed cache/limiter, strict SQL
  execution deadline, or full cloud load/cost test. A five-second connection
  timeout is not a query-execution deadline. One native-thread-limited worker
  is the validated baseline. Swagger's external assets are a separate offline
  availability limitation.
- **Retrieval completeness:** text index updates, full-corpus embedding coverage,
  filtered semantic ranking, multilingual retrieval, geospatial/proximity search,
  pagination cursors and total-count answers are not demonstrated capabilities.
- **Scaling to 10 million rows:** 384 float32 dimensions alone require
  15,360,000,000 bytes (15.36 GB decimal), before IDs, metadata, index overhead,
  replicas or process duplication. This is a dimensional calculation, not a
  measured deployment size. Exact `IndexFlatIP` scans would need benchmarking;
  approximate indexes/quantization, sharding, batched encoding, update pipelines
  and retrieval-quality trade-offs are future design work. SQL filters need
  suitable indexes/query plans and bounded execution. Multiple API workers need
  shared rate limits/cache and deliberate model-memory sizing.

## 12. Individual contribution summary supported by repository evidence

The repository establishes implementation milestones and artifacts, not a
verified time allocation or proof of sole authorship. Use the following as a
candidate contribution summary and confirm the presenter's role before using
first-person ownership claims:

| Evidenced work | Supporting milestone/source |
| --- | --- |
| Domain sample/taxonomy and cleaning/profiling | Week 1 notebook/scripts; Week 2 commit `e217371`. |
| Entity extraction, labeling/review workflow and evaluation | Week 3 commit `fdabd74`; source and provenance reports. |
| Query parser, validation and SQL safety | Week 4 commit `074cfe2` and merge `2fd5b49`. |
| Retrieval implementation and comparison | Week 5 commit `8f046c8`. |
| Signal extraction, batch processing and diagnostic review | Week 6 commits `07a13b2`, `8bd5044`. |
| Intent model comparison and integration | Week 7 commit `05fbfc7`. |
| Summarization, answerability and frozen evaluation discipline | Week 8 commit `7ea9505`; eight retained local documentation files. |
| Contextual compliance screening and fresh-set evaluation | Week 9 commit `ea925a0`. |
| API, operational controls, Docker packaging | Week 10 commit `df4425d`. |
| Streamlit product workflow and documented verification | Week 11 commit `e330fe5`; manual MySQL observations supplied by the user. |

The 21-record entity reference was teammate-provided; the 20 summary quality
ratings were AI-generated; the user reviewed/confirmed some reference material
and performed the manual MySQL verification. Do not attribute these to the
presenter as independently authored human evaluation. This Week 12 consolidation
and coverage reporting were prepared with Codex assistance; it adds no new
model/feature implementation. [S3,S8,S11,S13]

## 13. Recommended improvements and final readiness audit

Priority order is evidence quality and release safety, then operational hardening,
then scale/features. These are recommendations, not work completed in this task.

| Priority | Remaining deliverable or discrepancy | Readiness assessment / next action |
| --- | --- | --- |
| Immediate | 15–20 slides and 5–10 page written report | Intentionally not created. This handoff supplies numbers, methods, scope and source references for them. |
| Immediate | Recorded 3–5 minute demo and rehearsal/Q&A | No recorded video artifact is evidenced. Prepare a privacy-safe recording and rehearse the verified local flows. |
| Immediate | Public cloud hosting | Not completed; local API/UI, local MySQL and historical local Docker are separate achievements. Resolve data/credential issues and hosting resource requirements first. |
| Immediate | Project-wide 70% coverage | 67.41% statements / 66.89% combined is below target. Add purposeful tooling/deployment tests in a separately authorized task; do not exclude untested files to manufacture a pass. |
| Immediate | Independent human evaluation | Complete Week 3 local labels; obtain genuine teammate summary ratings and independently reviewed relevance/compliance labels. Preserve prior metrics and create fresh evaluation versions. |
| Next | Missed model-quality targets | Investigate scoped quantities, amenity ambiguity and indirect compliance language on development data, then use new untouched tests. No retraining/tuning performed here. |
| Next | Broader MySQL integration | Manual success is one query. Expand authorized schema/config/error/boundary tests; align the older Week 4 test's DB aliases/name with the serving configuration in future work. |
| Next | Operational production readiness | Auth/TLS, SQL deadlines, monitored deployment, persistent metrics, shared limiter/cache, load/cost measurements and recovery plans. |
| Later | Filtered semantic retrieval and full-corpus index | Requirements' illustrative search composition is not implemented. Design and evaluate it explicitly rather than changing the description of current behavior. |
| Later | Larger/representative evaluations and scalability | Real queries, independently annotated holdouts, uncertainty reporting, incremental indexing and measured approximate-search trade-offs. |

**Documentation discrepancies resolved by this handoff:** earlier Week 3
missing-package/test-discovery statements describe a legacy environment; the
current compatible suite passes. Earlier Week 6 text deferred full export, but
the final report records 55,212 rows. Week 8 preliminary development scores,
draft reference notes and rating method keys are superseded by frozen aggregate
results and disclosed provenance. Week 10's historical “MySQL unverified” result
remains correct for that run; Week 11 adds separate manual success. Prior
unstaged/uncommitted descriptions are historical; the current implementation
baseline is committed at `e330fe5`. Existing historical artifacts are preserved.

No confidence intervals, broader answerability score, real-user usefulness
estimate, cloud deployment measurement, BM25 10k latency comparison, or calibrated
final-Hybrid intent confidence result is supplied by the inspected reports.
These gaps must remain “not measured/not established,” not inferred metrics.

## 14. Source register and guidance for the next author

Repository-relative paths identify the supporting evidence. The document's
tables include the necessary aggregate results so another assistant can draft
the presentation/report without opening the private repository. Detailed local
artifacts may contain private records; use aggregates here, not copied examples.

| Ref | Authoritative source files and scope |
| --- | --- |
| S0 | `NLP_Project_v2.pdf`, pp. 7–23: original weekly deliverables/targets and Week 12 requirements. Illustrative code is a specification sketch, not evidence of implemented hybrid search. |
| S1 | `data/processed/taxonomy.json`, `data/processed/listing_sample.csv`, `data/processed/sample_queries.csv`, `notebooks/week1_data_exploration.ipynb`, `tests/test_week1.py`: counts and saved 99.40% lexical coverage; aggregates checked without exposing rows. |
| S2 | `scripts/text_cleaning.py`, `data/processed/week2_profile.json`, `data/processed/week2_examples.csv`, `tests/test_week2.py`: seven operations, 40 mappings, profile and 43 tests. |
| S3 | `docs/week3_regex_development.md`; `data/labeled/week3_teammate_gold_test_21_evaluation.json` overall metrics; frozen local-test manifest and annotation workflow: exact-span results and label provenance. |
| S4 | `docs/week4_query_parser.md`, `docs/week4_eval_review.md`, `data/week4/query_eval.json`; `scripts/query_parser.py`, `schema_validator.py`, `sql_generator.py`: curated exact matches, safety and supported subset. |
| S5 | `docs/week5_evaluation.md`; `scripts/semantic_searcher.py`, `compare_week5_search.py`, `evaluate_week5.py`, `benchmark_week5.py`: graded metrics, temporary 10k benchmark methodology and deployed corpus. |
| S6 | `docs/week6_final_report.md`; `scripts/signal_extractor.py`, `process_week6_listings.py`, `evaluate_week6_gold.py`: structured/free-text metrics, unknown-flag scoring and eligible-row export. |
| S7 | `docs/week7_evaluation.md`; `scripts/query_intent_classifier.py`, `week7_search_pipeline.py`, model comparison/training scripts: baseline/Hybrid CV, holdout, stress results and selection caveats. |
| S8 | `docs/week8_public_summary.md`, `docs/week8_answerability.md`, `docs/week8_release_checks.json`; retained read-only `docs/week8_final_report.md`, `week8_hybrid_optimization.md`, `week8_development_evaluation.md`; aggregate `data/processed/week8_eval/dev_freeze_verification.json`, `test_rouge_frozen.json`, `final_ratings_summary.json`: frozen metrics, provenance and superseded development stages. |
| S9 | `docs/week9_generalization.md`, `docs/week9_v12_fresh_evaluation.json`, `docs/week9_v11_fresh_evaluation.json`, `docs/week9_holdout_evaluation.json`; compliance rule/context modules: controlled fresh-set comparison and failures. |
| S10 | `docs/week10_api.md`, `docs/week10_final_report.md`, `docs/week10_verification.json`; `api/routes.py`, `schemas.py`, `services.py`, cache/limiter/middleware/config modules: contracts, operational settings, historical Docker and timing evidence. |
| S11 | `docs/week11_streamlit.md`, `docs/week11_verification.json`; `ui/app.py`, `ui/client.py`, `ui/workflows.py`, `streamlit_app.py`: UI semantics, historical 207-test/browser run and separately attributed manual MySQL session. |
| S12 | `docs/week12_test_coverage.md`, `docs/week12_test_summary.json`, `docs/week12_coverage.json`, `docs/week12_coverage.ini`: newly measured counts, skips, coverage denominator, module-level results and reproduction. |
| S13 | Local Git milestone subjects and hashes through `e330fe5`: implementation chronology; not independent individual-contribution certification. |
| S14 | `requirements-api-lock.txt`, `requirements-api-linux-arm64.lock`, `requirements-ui-lock.txt`, `Dockerfile`, `compose.api.yaml`, `deploy/runtime-sources.json`, `deploy/runtime_assets.py`, `deploy/prepare_assets.py`: environment and deployment boundaries. |

For charts, keep development, original holdout, fresh synthetic tests, manual
sessions and current coverage in separate labeled series. For architecture
slides, draw separate retrieval branches. For the conclusion, emphasize an
inspectable local engineering integration with measured limitations rather than
claiming all rubric targets or production deployment are complete.
