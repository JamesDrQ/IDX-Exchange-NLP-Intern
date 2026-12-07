# Week 10 final engineering report

December 6, 2026. **Docker Linux ARM64 deployment and local/container inference
parity are verified.** Live MySQL remains unverified. No Git submission, branch
change, history rewrite, or image publication occurred.

## Deliverables

| Requirement | Implementation and evidence |
| --- | --- |
| FastAPI, at least eight endpoints | Ten routes exercised over real HTTP locally and in Docker. |
| Required search, query parsing, entities, summaries and compliance | Real unchanged NLP inference with typed requests/responses. |
| Additional capabilities | Signals, intent, structured search, health, readiness. SQL has fixture verification; live DB pending. |
| Pydantic validation | Strict types, extra-field rejection, bounded strings/numbers; tested. |
| Response cache | Thread-safe TTL/LRU; 300 s, 1,024 entries, 32 MiB total, 1 MiB/entry; exact-text/version keys and immutable payloads; tested. |
| Rate limiting | Ten admissions/IP per rolling second; cached requests included; 429/Retry-After and explicit proxy trust; tested. |
| Logging/errors | Server IDs, safe JSON fields/envelopes; no sentinel leakage. |
| Operational limits | 256 KiB streamed-body bound, four inference admissions, separate readiness and overload responses; tested. |
| OpenAPI/Swagger | Ten schemas with examples, constraints, errors, headers, versions and limitations; tested. |
| Docker | Pinned Python 3.11 ARM64 base, CPU dependency lock, non-root, source allowlist, read-only assets/root, offline models, healthcheck. Actual build and runtime checks passed. |

## Final targeted deployment verification

Docker Desktop 4.79.0 / Engine 29.5.3 became available. The existing deployment
required two narrow fixes:

- `api/services.py` now verifies the exact frozen `PY3` Punkt path consumed by
  NLTK. The unversioned path was absent from the minimal bundle. No tokenizer,
  pickle, or frozen NLP implementation changed.
- `compose.api.yaml` now uses a bridge network because Docker Desktop did not
  publish the localhost port on the internal-only network. Binding remains
  `127.0.0.1:8000`; this is not an egress-isolated deployment. Model initialization
  was independently verified with `--network none`.

`tests/api/test_deployment.py` includes the tokenizer-path regression and updated
network/binding assertions. No additional features or optimization were introduced.

Verified results:

- Image built using the existing 58-package Linux ARM64 hash lock. Every installed
  version matched; container `pip check` passed. Python 3.11.16, PyTorch 2.14.1+cpu,
  native imports and frozen artifact deserialization worked on Linux.
- Healthy in 10.754 seconds including probe polling; UID 10001, one worker,
  native thread counts of one, read-only root and asset mount verified.
- All 17 mounted runtime files and 18 frozen sources passed preflight. All models
  initialized successfully with networking disabled and without downloads.
- All ten routes and 12 local/container parity cases passed (numeric tolerance
  1e-6), including semantic/BM25, Swagger/OpenAPI, validation, body-size/chunked
  limits and error sanitization. Structured search retained disabled-database
  failure and pre-query rejection behavior; live SQL success is not claimed.
- 115 container and 12 local-baseline request records had approved fields and
  unique IDs. Privacy sentinels were absent from complete logs and errors.
- Ten exported image layers were scanned (46,420 regular files). All 37 application
  file hashes matched the allowlist; no prohibited paths or known historical
  credential values were found. Application files also matched no private excerpts
  from the 1,000-row corpus. This is a bounded content audit, not a complete
  base-image vulnerability assessment.
- The container logged application shutdown and process completion, exit 143 after
  SIGTERM, no OOM; stop/inspection took 0.521 seconds. Container/network removed,
  offline helper removed automatically, local baseline stopped. Image retained locally.

## Tests and integrity

- **170 API tests passed**: original 154 operational/API tests plus 16 deployment checks.
- **629 original regressions passed**, same four exclusions. No historical
  predictions or evaluation outputs were regenerated.
- Week 8/9 freezes, fresh dataset/freeze manifest, six runtime artifact hashes,
  Punkt and MiniLM checks passed again. Both existing environments are preserved.
- From the targeted 213-file baseline, six files changed and **207 are byte-identical**.
  All eight pre-existing Week 8 documents, frozen sources/artifacts, requirement
  locks and historical outputs remain unchanged.
- The exact **45-file proposed commit allowlist remains unchanged** and passed
  the secret/private-excerpt/path/whitespace audit. No files were added in this run.

## Measurements

Prior sequential local HTTP medians, 20 samples/pass: semantic search **16.935 ms
MISS / 2.745 ms HIT**; hybrid summary **4.846 ms MISS / 2.760 ms HIT**.

Final Docker HTTP run, one client IP with recovery pacing included in throughput:

| Workload | Results | Attempts/s | Successes/s | Median / p95 ms |
| --- | --- | ---: | ---: | --- |
| 30 cached calls | 30 HIT / 200 | 9.351 | 9.351 | 10.030 / 14.195 |
| 30 uncached summaries | 16 MISS / 200; 14 overload / 503 | 8.446 | 4.505 | 79.055 / 145.874 |
| 30 simultaneous cached calls | 10 HIT / 200; 20 rate-limited / 429 | 27.786 | 9.262 | 14.440 / 18.926 |

Latencies include successes/rejections. Post-test resource snapshot: 517.9 MiB of
2 GiB, five PIDs, 39.88% CPU. These are observations, not production guarantees or
peak sizing. The expected offline-Hub fallback and non-root pip-cache warning
were harmless; the local suite retained its OpenTelemetry deprecation warning.

## Remaining limitations and submission disposition

- No authorized fresh database credentials were configured. Live MySQL was not
  contacted; schema/readiness/query behavior remains fixture-tested only.
- Three old credential-containing blobs remain reachable in local history.
  Rotation/remediation is not evidenced. No old credential was reused or exposed
  by this work. Previously tracked listing-data distribution rights remain unresolved.
- Cache/rate limits remain process-local and reset on restart; one worker only.
  ARM64 is the verified target. Auth/TLS, SQL execution deadlines, external Swagger
  assets, and frozen NLP accuracy remain documented deployment limitations.

**Readiness:** the documented Linux ARM64 NLP deployment passes acceptance and is
ready for review/private submission. Live-database acceptance remains conditional
on authorized access. Unrestricted public publication is not cleared until the
historical credential and dataset distribution issues are resolved.

Changed in this targeted run: `api/services.py`, `compose.api.yaml`,
`tests/api/test_deployment.py`, `docs/week10_api.md`, `docs/week10_final_report.md`,
and `docs/week10_verification.json`. No frozen component changed.

See the [API/deployment guide](week10_api.md), [aggregate verification evidence](week10_verification.json),
and exact [45-file proposed commit allowlist](week10_submission_files.txt).
Branch: `feature/week7-query-intent`; Week 10 files remain untracked. Nothing was
staged, committed, pushed, merged, or published.
