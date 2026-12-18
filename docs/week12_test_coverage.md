# Week 12 test and coverage report

Measured December 16, 2026, from commit `e330fe5`, using the existing Python 3.11 API/UI environment. No tests or production modules were added or modified.

## Results

**834 passed, 0 failed, 0 errors, 4 skipped, 2 deselected**; 840 collected, 838 executed or skipped. Pytest runtime: 11.04 seconds (JUnit: 11.037 seconds). One existing OpenTelemetry deprecation warning.

| Suite | Passed | Failed/errors | Skipped | Deselected |
| --- | ---: | ---: | ---: | ---: |
| Weeks 1–9 and setup | 629 | 0 | 2 | 2 |
| API | 170 | 0 | 0 | 0 |
| UI | 35 | 0 | 2 | 0 |
| Total | 834 | 0 | 4 | 2 |

## Coverage and target

**Project-wide coverage is below the 70% target.** Statements: 4,016/5,958 = **67.41%**. Branch destinations: 1,314/2,010 = **65.37%**. Coverage.py combined score: (4,016 + 1,314)/(5,958 + 2,010) = **66.89%**.

The 40 production runtime modules exceed 70%: **92.41% statements, 86.69% branches, 90.95% combined**. This is a separate, explicitly enumerated role-based subtotal. It does not replace the 85-module project-wide denominator or turn the overall target into a pass.

| Scope | Modules | Statements covered/total | Statement % | Branches covered/total | Branch % | Combined % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Overall: runtime and tooling | 85 | 4016/5958 | 67.41 | 1314/2010 | 65.37 | 66.89 |
| Production runtime subtotal | 40 | 2984/3229 | 92.41 | 964/1112 | 86.69 | 90.95 |
| Production NLP and batch modules | 20 | 1599/1773 | 90.19 | 701/796 | 88.07 | 89.53 |
| API | 12 | 924/960 | 96.25 | 136/160 | 85.00 | 94.64 |
| UI plus entry point | 5 | 410/431 | 95.13 | 113/138 | 81.88 | 91.92 |
| All scripts, including offline tools | 62 | 2563/4327 | 59.23 | 1031/1620 | 63.64 | 60.43 |
| All deployment modules | 6 | 119/240 | 49.58 | 34/92 | 36.96 | 46.08 |
| Other preparation/evaluation/deployment tools | 45 | 1032/2729 | 37.82 | 350/898 | 38.98 | 38.10 |

Rows overlap: API, UI and production NLP are components of the runtime subtotal; all scripts and all deployment modules also contain tooling. They must not be summed together.

## Scope and exclusions

The configuration discovers unexecuted namespace-package files, so untested utilities count as zero. It measures all Python files in `scripts/`, `api/`, `ui/`, `deploy/`, and the Streamlit launcher. Tests, virtual-environment packages, datasets, notebooks and documentation are outside the application/tooling denominator. **Zero source lines are excluded**: the default line and partial-branch exclusion lists are cleared. No low-coverage source module is omitted from the overall score.

Runtime means all API/UI modules; the launcher; deployment entrypoint, healthcheck and runtime asset validator; and these complete NLP/batch modules (including their CLI code):

`scripts/answerability_checker.py`, `scripts/compare_week5_search.py`, `scripts/compliance_checker.py`, `scripts/compliance_context.py`, `scripts/compliance_context_patterns.py`, `scripts/compliance_patterns.py`, `scripts/database_config.py`, `scripts/entity_extractor.py`, `scripts/listing_summarizer.py`, `scripts/process_week6_listings.py`, `scripts/query_intent_classifier.py`, `scripts/query_parser.py`, `scripts/sample_week6_signals.py`, `scripts/schema_validator.py`, `scripts/semantic_searcher.py`, `scripts/signal_extractor.py`, `scripts/sql_generator.py`, `scripts/text_cleaning.py`, `scripts/week7_search_pipeline.py`, `scripts/week8_search_pipeline.py`.

The subtotal therefore retains lower-coverage runtime helpers such as `sample_week6_signals.py` and the mixed runtime/comparison module `compare_week5_search.py`. The remaining 45 modules are preparation, labeling, training, evaluation, benchmarking, demonstration and deployment-audit tools; they remain included in the overall result. Their combined coverage is 38.10%.

Coverage is in-process execution evidence, not model accuracy. Existing tests use real cached models where designed, synthetic executors and small fixtures elsewhere. Subprocess or previously running HTTP/container activity is not credited to this run. Historical Docker/manual checks do not add coverage hits.

### Skipped tests

- `tests.test_setup.test_mysql_connection`: Live MySQL check requires RUN_MYSQL_INTEGRATION=1.
- `tests.test_week4_integration.test_query_parser_to_read_only_mysql_select`: MySQL integration unavailable: set MYSQL_USER/DB_USER and MYSQL_PASSWORD/DB_PASSWORD.
- `tests.ui.test_live.test_real_api_product_journey`: Start the local API and set IDX_UI_LIVE_TESTS=1 for real HTTP integration.
- `tests.ui.test_live.test_real_client_cache_and_unknown_keywords`: Start the local API and set IDX_UI_LIVE_TESTS=1 for real HTTP integration.

`RUN_MYSQL_INTEGRATION=0` was explicit; database credential variables were absent. The Week 4 test also requires older MYSQL/DB aliases and uses a fixed database name, so it does not automatically validate the API configuration. The opt-in UI live suite targets a database-disabled server; `IDX_UI_LIVE_TESTS=0` preserved the existing database-enabled service. Historical live UI and December 16 manual MySQL evidence remains in `docs/week11_verification.json`.

### Deselected tests

- `tests/test_week8_summarization.py::GenerationTests::test_generation_is_reproducible_and_preserves_annotations`: Regenerates frozen summary predictions; excluded to preserve existing evaluation artifacts.
- `tests/test_week8_hybrid_optimization.py::test_dev_only_generation_never_reads_references_or_test_text`: Runs development summary generation; excluded under the no-regeneration scope.

These are test-selection exclusions, not source-coverage exclusions. Their generator modules remain in the denominator. Other existing tests exercise small synthetic evaluation fixtures without rerunning the complete historical evaluations.

## Reproduction

Only `coverage==7.13.1` was added to `.venv/idx-nlp-api`; every pre-existing installed version was preserved. The legacy environment was not modified. `pytest-cov`, spaCy, retraining, and a new environment were unnecessary.

From the repository root, after installing coverage in that compatible environment:

```sh
.venv/idx-nlp-api/bin/python -m pip install coverage==7.13.1
PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 \
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
TOKENIZERS_PARALLELISM=false RUN_MYSQL_INTEGRATION=0 IDX_UI_LIVE_TESTS=0 \
  .venv/idx-nlp-api/bin/python -B -m coverage run \
  --rcfile=docs/week12_coverage.ini -m pytest tests -q -p no:cacheprovider \
  -k 'not generation_is_reproducible_and_preserves_annotations and not dev_only_generation' \
  --junitxml=/tmp/idx-week12-pytest.xml
.venv/idx-nlp-api/bin/python -m coverage json \
  --rcfile=docs/week12_coverage.ini -o docs/week12_coverage.json
.venv/idx-nlp-api/bin/python -m coverage report --rcfile=docs/week12_coverage.ini
```

The binary coverage database and raw log/JUnit files are temporary (`/tmp/idx-week12.coverage`, `/tmp/idx-week12-pytest.log`, `/tmp/idx-week12-pytest.xml`). Published JSON uses repository-relative module paths and contains no raw MLS data or credentials. Machine-readable outputs: [coverage lines and branches](week12_coverage.json), [sanitized counts and component aggregates](week12_test_summary.json).

## Per-module results

| Module | Statements covered/total | Statement % | Branches covered/total | Combined % |
| --- | ---: | ---: | ---: | ---: |
| `api/__init__.py` | 0/0 | 100.00 | 0/0 | 100.00 |
| `api/cache.py` | 53/55 | 96.36 | 12/14 | 94.20 |
| `api/config.py` | 38/39 | 97.44 | 5/6 | 95.56 |
| `api/documentation.py` | 38/38 | 100.00 | 14/14 | 100.00 |
| `api/errors.py` | 36/38 | 94.74 | 2/2 | 95.00 |
| `api/main.py` | 47/47 | 100.00 | 0/0 | 100.00 |
| `api/middleware.py` | 55/65 | 84.62 | 14/22 | 79.31 |
| `api/operations.py` | 40/43 | 93.02 | 7/10 | 88.68 |
| `api/rate_limit.py` | 83/85 | 97.65 | 24/26 | 96.40 |
| `api/routes.py` | 71/71 | 100.00 | 6/6 | 100.00 |
| `api/schemas.py` | 250/250 | 100.00 | 4/4 | 100.00 |
| `api/services.py` | 213/229 | 93.01 | 48/56 | 91.58 |
| `deploy/audit_submission.py` | 0/71 | 0.00 | 0/38 | 0.00 |
| `deploy/entrypoint.py` | 7/19 | 36.84 | 1/4 | 34.78 |
| `deploy/healthcheck.py` | 9/11 | 81.82 | 1/2 | 76.92 |
| `deploy/prepare_assets.py` | 18/48 | 37.50 | 6/18 | 36.36 |
| `deploy/runtime_assets.py` | 35/35 | 100.00 | 12/12 | 100.00 |
| `deploy/verify_lock.py` | 50/56 | 89.29 | 14/18 | 86.49 |
| `scripts/acceptance_week10_api.py` | 0/118 | 0.00 | 0/32 | 0.00 |
| `scripts/annotate_week3_first.py` | 0/33 | 0.00 | 0/14 | 0.00 |
| `scripts/annotation_helper.py` | 3/3 | 100.00 | 0/0 | 100.00 |
| `scripts/answerability_checker.py` | 200/209 | 95.69 | 125/130 | 95.87 |
| `scripts/benchmark_week10_api.py` | 0/73 | 0.00 | 0/20 | 0.00 |
| `scripts/benchmark_week5.py` | 35/121 | 28.93 | 3/20 | 26.95 |
| `scripts/build_taxonomy_json.py` | 0/18 | 0.00 | 0/4 | 0.00 |
| `scripts/build_week5_embeddings.py` | 0/17 | 0.00 | 0/2 | 0.00 |
| `scripts/build_week5_faiss.py` | 0/31 | 0.00 | 0/4 | 0.00 |
| `scripts/compare_week5_search.py` | 22/37 | 59.46 | 4/10 | 55.32 |
| `scripts/compare_week7_models.py` | 0/20 | 0.00 | 0/2 | 0.00 |
| `scripts/compliance_checker.py` | 47/47 | 100.00 | 24/24 | 100.00 |
| `scripts/compliance_context.py` | 7/7 | 100.00 | 0/0 | 100.00 |
| `scripts/compliance_context_patterns.py` | 28/28 | 100.00 | 4/4 | 100.00 |
| `scripts/compliance_patterns.py` | 27/27 | 100.00 | 4/4 | 100.00 |
| `scripts/data_loading.py` | 13/18 | 72.22 | 2/4 | 68.18 |
| `scripts/database_config.py` | 16/16 | 100.00 | 4/4 | 100.00 |
| `scripts/demo_week8_search.py` | 0/78 | 0.00 | 0/18 | 0.00 |
| `scripts/demo_week9_submission.py` | 6/8 | 75.00 | 1/4 | 58.33 |
| `scripts/entity_extractor.py` | 153/173 | 88.44 | 66/76 | 87.95 |
| `scripts/evaluate_week3_dev.py` | 0/96 | 0.00 | 0/34 | 0.00 |
| `scripts/evaluate_week3_teammate_gold.py` | 0/136 | 0.00 | 0/58 | 0.00 |
| `scripts/evaluate_week3_test.py` | 37/70 | 52.86 | 14/26 | 53.12 |
| `scripts/evaluate_week4.py` | 0/66 | 0.00 | 0/24 | 0.00 |
| `scripts/evaluate_week5.py` | 74/96 | 77.08 | 23/38 | 72.39 |
| `scripts/evaluate_week6_gold.py` | 140/186 | 75.27 | 40/70 | 70.31 |
| `scripts/evaluate_week7_confidence.py` | 0/21 | 0.00 | 0/2 | 0.00 |
| `scripts/evaluate_week7_generalization.py` | 0/42 | 0.00 | 0/4 | 0.00 |
| `scripts/evaluate_week8_rouge.py` | 136/155 | 87.74 | 61/74 | 86.03 |
| `scripts/evaluate_week9.py` | 46/58 | 79.31 | 13/18 | 77.63 |
| `scripts/generate_week3_labels.py` | 0/25 | 0.00 | 0/8 | 0.00 |
| `scripts/generate_week7_candidates.py` | 0/38 | 0.00 | 0/12 | 0.00 |
| `scripts/generate_week8_summaries.py` | 31/78 | 39.74 | 7/30 | 35.19 |
| `scripts/interactive_annotator.py` | 198/246 | 80.49 | 75/106 | 77.56 |
| `scripts/listing_summarizer.py` | 371/395 | 93.92 | 217/242 | 92.31 |
| `scripts/prepare_taxonomy_review.py` | 0/9 | 0.00 | 0/0 | 0.00 |
| `scripts/prepare_week3_annotations.py` | 0/14 | 0.00 | 0/4 | 0.00 |
| `scripts/prepare_week3_dev.py` | 13/30 | 43.33 | 3/6 | 44.44 |
| `scripts/prepare_week3_samples.py` | 0/8 | 0.00 | 0/0 | 0.00 |
| `scripts/prepare_week5_data.py` | 0/16 | 0.00 | 0/2 | 0.00 |
| `scripts/prepare_week5_relevance.py` | 0/34 | 0.00 | 0/8 | 0.00 |
| `scripts/prepare_week6_gold.py` | 34/65 | 52.31 | 15/24 | 55.06 |
| `scripts/prepare_week6_holdout.py` | 76/100 | 76.00 | 26/38 | 73.91 |
| `scripts/prepare_week8_data.py` | 0/91 | 0.00 | 0/30 | 0.00 |
| `scripts/prepare_week8_review.py` | 122/134 | 91.04 | 47/56 | 88.95 |
| `scripts/process_week6_listings.py` | 66/82 | 80.49 | 12/18 | 78.00 |
| `scripts/query_intent_classifier.py` | 20/20 | 100.00 | 6/6 | 100.00 |
| `scripts/query_parser.py` | 118/119 | 99.16 | 42/42 | 99.38 |
| `scripts/run_week2_cleaning.py` | 0/31 | 0.00 | 0/2 | 0.00 |
| `scripts/sample_week6_signals.py` | 13/64 | 20.31 | 1/16 | 17.50 |
| `scripts/schema_validator.py` | 44/45 | 97.78 | 25/26 | 97.18 |
| `scripts/semantic_searcher.py` | 39/48 | 81.25 | 12/16 | 79.69 |
| `scripts/signal_extractor.py` | 209/220 | 95.00 | 102/114 | 93.11 |
| `scripts/split_week3_data.py` | 0/26 | 0.00 | 0/0 | 0.00 |
| `scripts/sql_generator.py` | 29/29 | 100.00 | 12/12 | 100.00 |
| `scripts/taxonomy_builder.py` | 0/22 | 0.00 | 0/6 | 0.00 |
| `scripts/text_cleaning.py` | 66/67 | 98.51 | 9/10 | 97.40 |
| `scripts/train_week7_hybrid.py` | 0/44 | 0.00 | 0/2 | 0.00 |
| `scripts/train_week7_intent.py` | 0/46 | 0.00 | 0/4 | 0.00 |
| `scripts/verify_week8_release.py` | 0/33 | 0.00 | 0/14 | 0.00 |
| `scripts/week7_search_pipeline.py` | 20/23 | 86.96 | 3/6 | 79.31 |
| `scripts/week8_search_pipeline.py` | 104/117 | 88.89 | 29/36 | 86.93 |
| `streamlit_app.py` | 2/2 | 100.00 | 0/0 | 100.00 |
| `ui/__init__.py` | 0/0 | 100.00 | 0/0 | 100.00 |
| `ui/app.py` | 309/330 | 93.64 | 99/124 | 89.87 |
| `ui/client.py` | 62/62 | 100.00 | 6/6 | 100.00 |
| `ui/workflows.py` | 37/37 | 100.00 | 8/8 | 100.00 |

## Remaining gap

A strict project-wide 70% requirement remains unmet. The largest unexercised areas are offline data preparation/training/evaluation entry points, standalone HTTP benchmarks, and some deployment utilities. Raising coverage would require separately authorized tests or controlled integration execution; arbitrary file exclusions or running expensive pipelines only to increase coverage would misrepresent this result.
