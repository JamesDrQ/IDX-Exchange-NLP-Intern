"""Lifetime-owned inference objects and thin adapters; no training or downloads."""
from dataclasses import asdict
from hashlib import sha256
import json
import math
import os
from pathlib import Path
from threading import RLock

from api.config import ROOT, Settings
from api.errors import APIError

MANIFEST = json.loads((Path(__file__).with_name("artifact_manifest.json")).read_text())


def verify_files(*names):
    for name in names:
        if sha256((ROOT / name).read_bytes()).hexdigest() != MANIFEST["files"][name]:
            raise ValueError("Artifact integrity check failed")


class Database:
    """Explicit opt-in; no .env loading, prompts, or credential defaults."""
    def __init__(self, settings, executor=None, probe=None):
        self.required = settings.database_required
        self.executor, self.probe = executor, probe
        self.mode = "injected" if executor is not None else "mysql" if settings.database_enabled else "disabled"
        self.config = None
        if self.mode == "mysql":
            try:
                from scripts.database_config import mysql_settings
                self.config = mysql_settings()
            except (ValueError, TypeError):
                pass

    def __call__(self, sql, params):
        from scripts.week8_search_pipeline import DatabaseUnavailable, MySQLExecutor
        if self.executor is not None:
            return self.executor(sql, params)
        if self.config is None:
            raise DatabaseUnavailable("Database unavailable")
        return MySQLExecutor(settings=self.config)(sql, params)

    def readiness(self):
        ready, code = False, "DATABASE_DISABLED"
        if self.mode == "injected":
            try:
                ready = self.probe is not None and self.probe() is True
            except Exception:
                ready = False
            code = "INJECTED_PROBE_PASSED" if ready else "DATABASE_UNVERIFIED"
        elif self.mode == "mysql":
            code = "DATABASE_NOT_CONFIGURED"
            if self.config is not None:
                try:
                    # A real bounded schema/access probe, not merely nonempty credentials.
                    self("SELECT id, L_ListingID, L_Remarks, L_City, L_SystemPrice, "
                         "L_Keyword2, LM_Dec_3, PoolPrivateYN, PoolFeatures "
                         "FROM rets_property LIMIT 0", [])
                    ready, code = True, "DATABASE_AVAILABLE"
                except Exception:
                    code = "DATABASE_UNAVAILABLE"
        return dict(ready=ready, required=self.required, reason_code=code, mode=self.mode)


class Services:
    """Factories can be overridden in tests; production always uses real modules."""
    def __init__(self, settings: Settings, *, executor=None, database_probe=None, factories=None):
        self.settings = settings
        self.database = Database(settings, executor, database_probe)
        self.factories = factories or {}
        self.components = {}
        self.failures = {}
        self.locks = {}
        self.started = False

    def _load(self, name, factory):
        try:
            component = self.factories.get(name, factory)()
            if component is None:
                raise ValueError("Missing component")
            self.components[name] = component
            self.locks[name] = RLock()
        except Exception:
            # Do not retain exception messages or tracebacks containing source data.
            self.failures[name] = "DEPENDENCY_UNAVAILABLE"

    def initialize(self):
        if self.started:
            return
        # The frozen SemanticSearcher uses a Hub name. Force cache-only resolution
        # before importing that library; model preparation is a separate operation.
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
        # Bound native thread pools before imports. The audited macOS pip wheels
        # crash on inference with their default parallel runtime configuration.
        for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
            os.environ[variable] = "1"
        os.environ["TOKENIZERS_PARALLELISM"] = "false"

        def entities():
            verify_files("data/processed/taxonomy.json")
            from scripts.entity_extractor import EntityExtractor
            return EntityExtractor()

        def signals():
            from scripts.signal_extractor import SignalExtractor
            return SignalExtractor(entity_extractor=self.require("entities"))

        def analysis():
            verify_files("data/models/week7_intent_classifier_hybrid.joblib", "data/processed/valid_cities.txt")
            from scripts.week7_search_pipeline import Week7SearchPipeline
            return Week7SearchPipeline()

        def parser():
            if "intent" in self.components:
                return self.components["intent"].parser
            verify_files("data/processed/valid_cities.txt")
            from scripts.query_parser import QueryParser, load_valid_cities
            return QueryParser(load_valid_cities(ROOT / "data/processed/valid_cities.txt"))

        def answerability():
            from scripts.answerability_checker import AnswerabilityChecker
            return AnswerabilityChecker(parser=self.require("parser"))

        def summarizer():
            verify_files("data/processed/taxonomy.json")
            import nltk
            # NLTK's loader selects PY3, but find() first checks the literal path.
            # Verify the same frozen file in a minimal offline runtime bundle.
            resource = nltk.data.find("tokenizers/punkt/PY3/english.pickle")
            with resource.open() as handle:
                if sha256(handle.read()).hexdigest() != MANIFEST["punkt_sha256"]:
                    raise ValueError("Tokenizer integrity check failed")
            from scripts.listing_summarizer import ListingSummarizer
            return ListingSummarizer()

        def compliance():
            from scripts.compliance_checker import ComplianceChecker
            return ComplianceChecker()

        def semantic():
            verify_files("data/models/week5_faiss.index", "data/processed/week5_listings.csv")
            from huggingface_hub.constants import HF_HUB_CACHE
            cached = Path(HF_HUB_CACHE) / "models--sentence-transformers--all-MiniLM-L6-v2"
            revision = MANIFEST["minilm_revision"]
            if (cached / "refs/main").read_text().strip() != revision:
                raise ValueError("Embedding model revision mismatch")
            for name, digest in MANIFEST["minilm_files"].items():
                if sha256((cached / "snapshots" / revision / name).read_bytes()).hexdigest() != digest:
                    raise ValueError("Embedding model integrity failure")
            from scripts.semantic_searcher import SemanticSearcher
            import torch
            import faiss
            torch.set_num_threads(1)
            faiss.omp_set_num_threads(1)
            searcher = SemanticSearcher()
            searcher.load_index()
            if searcher.index.d != searcher.model.get_embedding_dimension():
                raise ValueError("Index dimension mismatch")
            return searcher

        def bm25():
            verify_files("data/processed/week5_listings.csv")
            import pandas as pd
            from scripts.compare_week5_search import build_bm25
            df = self.components["semantic"].df if "semantic" in self.components else pd.read_csv(
                ROOT / "data/processed/week5_listings.csv", dtype={"L_ListingID": str})
            return df, build_bm25(df)

        def structured():
            from scripts.week8_search_pipeline import Week8SearchPipeline
            return Week8SearchPipeline(analyzer=self.require("intent"),
                checker=self.require("answerability"), summarizer=self.require("summarizer"),
                executor=self.database, result_limit=self.settings.result_limit)

        for name, factory in (("entities", entities), ("signals", signals), ("intent", analysis),
                ("parser", parser), ("answerability", answerability), ("summarizer", summarizer),
                ("compliance", compliance), ("semantic", semantic), ("bm25", bm25), ("structured", structured)):
            self._load(name, factory)
        self.started = True

    def require(self, name):
        if name not in self.components:
            raise APIError(503, "DEPENDENCY_UNAVAILABLE", "A required NLP capability is unavailable")
        return self.components[name]

    def readiness(self):
        database = self.database.readiness()
        capabilities = {}
        for name in (*self.components, *self.failures):
            ready = name in self.components
            required = name != "structured" or self.settings.database_required
            if name == "structured":
                ready = ready and database["ready"]
            capabilities[name] = dict(ready=ready, required=required,
                reason_code="AVAILABLE" if ready else "DEPENDENCY_UNAVAILABLE")
        ready = self.started and all(c["ready"] for c in capabilities.values() if c["required"])
        ready = ready and (not database["required"] or database["ready"])
        return dict(status="ready" if ready else "not_ready", capabilities=capabilities, database=database)

    def search(self, request):
        backend = self.require(request.method)
        with self.locks[request.method]:
            if request.method == "semantic":
                import faiss
                faiss.omp_set_num_threads(1)
                results = backend.search(request.query, request.top_k)
                count = len(backend.df)
            else:
                from scripts.compare_week5_search import bm25_search
                df, index = backend
                results = bm25_search(df, index, request.query, request.top_k)
                count = len(df)
        return dict(query=request.query, method=request.method,
            score_type="cosine_similarity" if request.method == "semantic" else "bm25",
            corpus_version=MANIFEST["files"]["data/processed/week5_listings.csv"],
            model_version=MANIFEST["minilm_revision"] if request.method == "semantic" else "rank-bm25:0.2.2",
            corpus_size=count, structured_filters_enforced=False, results=results)

    def parse(self, request):
        checker = self.require("answerability")
        from scripts.answerability_checker import normalize_query
        text = normalize_query(request.query)
        try:
            filters = self.require("parser").parse(text)
        except (ValueError, TypeError, OverflowError):
            raise APIError(422, "INVALID_QUERY", "Query cannot be represented as supported filters") from None
        self._finite_filters(asdict(filters))
        return dict(query=request.query, normalized_query=text, filters=asdict(filters),
            validation_errors=checker.validator.validate(filters),
            answerability=checker.check_pre_query(request.query, filters))

    def extract_entities(self, request):
        extractor = self.require("entities")
        spans = [dict(start=a, end=b, label=label, text=request.text[a:b])
                 for a, b, label in extractor.extract_spans(request.text)]
        return dict(spans=spans, values=extractor.extract_all(request.text))

    def extract_signals(self, request):
        return self.require("signals").extract_signals(request.listing.model_dump(exclude_unset=True))

    def classify(self, request):
        analyzer = self.require("intent")
        with self.locks["intent"]:
            return analyzer.classifier.predict(request.query)

    def summarize(self, request):
        summarizer = self.require("summarizer")
        fields = request.source_fields.model_dump(exclude_unset=True)
        with self.locks["summarizer"]:
            evidence = summarizer.supported_evidence(request.remarks, fields)
            hybrid = None
            if request.method == "hybrid":
                summary = summarizer.hybrid_summary(request.remarks, fields, request.num_sentences)
                hybrid = summarizer.hybrid_evidence(request.remarks, fields)
            elif request.method == "extractive":
                hints = {key: value["value"] for key, value in evidence["fields"].items()}
                summary = summarizer.extractive_summary(request.remarks, hints, request.num_sentences)
            else:
                summary = summarizer.lead2_summary(request.remarks)
        return dict(summary=summary, summary_available=bool(summary), method=request.method,
            num_sentences=request.num_sentences, supported_evidence=evidence, hybrid_evidence=hybrid)

    def structured_search(self, request):
        pipeline = self.require("structured")
        # Same shared classifier/summarizer locks as the standalone endpoints.
        with self.locks["intent"], self.locks["summarizer"]:
            result = pipeline.search(request.query, request.summary_method)
        self._finite_filters(result["filters"])
        if result["status"] == "database_error":
            raise APIError(503, result["reason_code"], "Structured search database is unavailable")
        if result["status"] == "error":
            raise APIError(500, result["reason_code"], "Structured search could not be completed")
        return result

    @staticmethod
    def _finite_filters(filters):
        if any(isinstance(value, float) and not math.isfinite(value) for value in filters.values()):
            raise APIError(422, "INVALID_QUERY", "Query numeric bounds must be finite")

    def check_compliance(self, request):
        checker = self.require("compliance")
        from scripts.compliance_patterns import LIBRARY_VERSION
        return dict(checker.check_listing(request.text), rule_version=LIBRARY_VERSION)

    def close(self):
        summarizer = self.components.get("summarizer")
        if summarizer is not None:
            summarizer._analyze.cache_clear()
        self.components.clear()
        self.database.config = None
        self.started = False
