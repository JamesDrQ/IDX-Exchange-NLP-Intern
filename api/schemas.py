"""Strict HTTP contracts; original NLP dataclasses/dictionaries remain unchanged."""
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator


def nonblank(value: str) -> str:
    if not value.strip():
        raise ValueError("Must not be blank")
    return value  # Offsets always refer to the unmodified request text.


Query = Annotated[str, Field(min_length=1, max_length=2000), AfterValidator(nonblank)]
Text = Annotated[str, Field(min_length=1, max_length=20000), AfterValidator(nonblank)]
ShortText = Annotated[str, Field(max_length=500)]
Count = Annotated[int, Field(ge=0, le=1000000)]
Number = Annotated[int | float, Field(ge=0, le=1e15)]
Scalar = str | int | float | bool | None
Method = Literal["hybrid", "extractive", "lead2"]
Intent = Literal["browsing", "researching", "high_intent_inquiry"]
Category = Literal["race", "color", "religion", "sex", "national_origin", "familial_status", "disability"]
Label = Literal["BEDROOM", "BATHROOM", "SQFT", "PRICE", "AMENITY"]
DatabaseFlag = bool | Literal[0, 1] | Annotated[str, Field(max_length=32)] | None


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class QueryRequest(Model):
    query: Query


class TextRequest(Model):
    text: Text


class SearchRequest(QueryRequest):
    top_k: int = Field(default=5, ge=1, le=100)
    method: Literal["semantic", "bm25"] = "semantic"


class StructuredRequest(QueryRequest):
    summary_method: Method = "hybrid"


class SourceFields(Model):
    L_ListingID: Annotated[str, Field(max_length=128)] | None = None
    L_City: ShortText | None = None
    L_SystemPrice: Number | None = None
    L_Keyword2: Count | None = None
    LM_Dec_3: Number | None = None
    BedroomsTotal: Count | None = None
    BathroomsTotalDecimal: Number | None = None
    ListPrice: Number | None = None
    City: ShortText | None = None
    PoolPrivateYN: DatabaseFlag = None
    PoolFeatures: ShortText | None = None
    FireplaceYN: DatabaseFlag = None
    GarageYN: DatabaseFlag = None
    ViewYN: DatabaseFlag = None
    View: ShortText | None = None
    PropertyCondition: ShortText | None = None


class Listing(SourceFields):
    L_Remarks: Annotated[str, Field(max_length=20000)] | None = None


class SignalsRequest(Model):
    listing: Listing


class SummaryRequest(Model):
    remarks: Annotated[str, Field(max_length=20000)] = ""
    source_fields: SourceFields = Field(default_factory=SourceFields)
    method: Method = "hybrid"
    num_sentences: int = Field(default=2, ge=2, le=3)

    @model_validator(mode="after")
    def lead2_length(self):
        if self.method == "lead2" and self.num_sentences != 2:
            raise ValueError("lead2 always uses two sentences")
        return self


class Filters(Model):
    city: str | None = None
    price_min: int | None = None
    price_max: int | None = None
    bedrooms_min: int | None = None
    bedrooms_max: int | None = None
    bathrooms_min: float | None = None
    bathrooms_max: float | None = None
    pool: bool | None = None


class Probabilities(Model):
    browsing: float = Field(ge=0, le=1)
    researching: float = Field(ge=0, le=1)
    high_intent_inquiry: float = Field(ge=0, le=1)


class IntentResult(Model):
    intent: Intent
    confidence: float = Field(ge=0, le=1)
    low_confidence: bool
    probabilities: Probabilities


class IntentResponse(IntentResult):
    query: str


class RecordIssue(Model):
    row_index: int
    listing_id: str | int | None
    fields: list[str] | None = None
    constraints: list[str] | None = None


class Answerability(Model):
    stage: str
    answerable: bool
    status: Literal["answerable", "unsupported", "invalid", "no_results", "missing_data", "insufficient_evidence", "database_error", "error"]
    reason_code: str
    explanation: str
    filters: Filters | None = None
    normalized_query: str | None = None
    required_fields: list[str] | None = None
    unparsed_fragments: list[str] | None = None
    strict_price_bounds: list[str] | None = None
    validation_errors: list[str] | None = None
    coverage_filters: Filters | None = None
    result_count: int | None = None
    incomplete_records: list[RecordIssue] | None = None
    inconsistent_records: list[RecordIssue] | None = None


class ParseResponse(Model):
    query: str
    normalized_query: str
    filters: Filters
    validation_errors: list[str]
    answerability: Answerability


class SearchHit(Model):
    listing_id: str
    remarks: str
    similarity: float | None = None
    score: float | None = None


class SearchResponse(Model):
    query: str
    method: Literal["semantic", "bm25"]
    score_type: Literal["cosine_similarity", "bm25"]
    corpus_version: str
    model_version: str
    corpus_size: int
    structured_filters_enforced: Literal[False] = False
    results: list[SearchHit]


class EntitySpan(Model):
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    label: Label
    text: str


class EntityValues(Model):
    bedrooms: int | float | None
    bathrooms: float | None
    price: int | float | None
    sqft: int | None
    amenities: list[str]


class EntitiesResponse(Model):
    spans: list[EntitySpan]
    values: EntityValues
    offset_unit: Literal["unicode_code_point"] = "unicode_code_point"
    end_exclusive: Literal[True] = True


class SignalEntities(Model):
    bedrooms: int | float | None
    bathrooms: float | None
    sqft: int | None
    price: int | float | None
    city: str | None


class SignalFlags(Model):
    private_pool: bool | None
    community_pool: bool | None
    pool: bool | None
    fireplace: bool | None
    garage: bool | None
    view: bool | None


class Keywords(Model):
    condition: list[str]
    financial: list[str]
    location: list[str]
    property_type: list[str]
    view: list[str]


class SignalsResponse(Model):
    listing_id: str | None
    entities: SignalEntities
    amenities: list[str]
    flags: SignalFlags
    keywords: Keywords
    property_condition: str | None


class Fact(Model):
    value: str | int | float
    source: str
    evidence: str


class Feature(Model):
    key: str
    value: str
    source: str
    evidence: str
    priority: int | None = None


class Evidence(Model):
    fields: dict[str, Fact]
    features: list[Feature]
    human_verified: Literal[False]
    status: Literal["automatically_source_supported_not_human_verified"]


class SupportedEvidence(Evidence):
    conflicting_features: list[str]
    conflicting_fields: list[str]


class HybridEvidence(Evidence):
    conditions: list[str]


class SummaryResponse(Model):
    summary: str
    summary_available: bool
    method: Method
    num_sentences: int
    supported_evidence: SupportedEvidence
    hybrid_evidence: HybridEvidence | None = None


class StructuredHit(Model):
    listing_id: str
    summary: str
    summary_available: bool
    requested_fields: dict[str, Scalar]
    supported_evidence: SupportedEvidence


class StructuredResponse(Model):
    query: str
    normalized_query: str
    filters: Filters
    intent: IntentResult | None
    pre_query: Answerability | None
    post_query: Answerability | None
    execution_attempted: bool
    results: list[StructuredHit]
    summary_method: Method
    result_limit: int
    has_more: bool
    answerable: bool
    status: str
    reason_code: str
    explanation: str


class Finding(Model):
    category: Category
    rule_id: str
    matched_text: str
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    severity: Literal["error", "warning", "info"]
    explanation: str
    recommended_action: str


class ComplianceResponse(Model):
    status: Literal["blocked", "review_required", "ready"]
    can_publish: bool
    requires_review: bool
    highest_severity: Literal["none", "info", "warning", "error"]
    findings: list[Finding]
    rule_version: str


class Capability(Model):
    ready: bool
    required: bool
    reason_code: str


class DatabaseStatus(Capability):
    mode: Literal["disabled", "mysql", "injected"]


class HealthResponse(Model):
    status: Literal["ok"] = "ok"
    version: str


class ReadyResponse(Model):
    status: Literal["ready", "not_ready"]
    capabilities: dict[str, Capability]
    database: DatabaseStatus


class ValidationIssue(Model):
    location: list[str | int]
    code: str


class ErrorDetail(Model):
    code: str
    message: str
    request_id: str
    details: list[ValidationIssue] = Field(default_factory=list)


class ErrorResponse(Model):
    error: ErrorDetail
