from datetime import date, datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StrictStr,
)

Source = Literal["gov24", "bizinfo"]
ConsultationScope = Literal["personal", "business", "both"]
SearchStatus = Literal["ok", "empty", "unavailable"]
Freshness = Literal["latest_verified", "previous", "unavailable"]
Verdict = Literal["match", "not_match", "needs_review"]
AnswerMode = Literal["rag", "template"]
ConsultationStatus = Literal["running", "completed", "partial", "failed"]
Node = Literal["PLAN", "PERSONAL", "BUSINESS", "VERIFY", "RESPONSE"]
StepStatus = Literal["running", "succeeded", "failed", "fallback"]
NonNegativeInt = Annotated[int, Field(strict=True, ge=0)]
SearchTopic = Annotated[StrictStr, Field(pattern=r"^[0-9A-Za-z가-힣][0-9A-Za-z가-힣 -]{0,59}$")]


def _to_utc(value: datetime) -> datetime:
    return value.astimezone(timezone.utc)


UtcDatetime = Annotated[AwareDatetime, AfterValidator(_to_utc)]


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PersonalConditions(RequestModel):
    residence: StrictStr | None = None
    age_years: NonNegativeInt | None = None
    income_band: StrictStr | None = None
    employment_status: StrictStr | None = None
    household_type: StrictStr | None = None
    housing_status: StrictStr | None = None
    education_status: StrictStr | None = None
    construction_worker_household: StrictStr | None = None
    income_code: StrictStr | None = None


class BusinessConditions(RequestModel):
    location: StrictStr | None = None
    industry: StrictStr | None = None
    operating_years: NonNegativeInt | None = None
    employee_count: NonNegativeInt | None = None
    annual_revenue_krw: NonNegativeInt | None = None
    annual_revenue_band: StrictStr | None = None


class ConfirmedConditions(RequestModel):
    personal: PersonalConditions | None = None
    business: BusinessConditions | None = None


class ConsultationRequest(RequestModel):
    question: Annotated[StrictStr, Field(min_length=1)]
    confirmed_conditions: ConfirmedConditions | None = None
    search_topic: SearchTopic | None = None
    scope: ConsultationScope | None = None


class RegionMentions(BaseModel):
    residence: str | None = None
    business: str | None = None


class ConditionDraft(BaseModel):
    scope: ConsultationScope
    suggested_conditions: ConfirmedConditions
    missing_fields: list[str]
    message: str
    search_topic: SearchTopic | None = None
    location_mentions: RegionMentions = Field(default_factory=RegionMentions)


class SourceResult(BaseModel):
    source: Source
    search_status: SearchStatus
    candidate_count: NonNegativeInt
    dataset_version_id: UUID | None = None
    collected_at: UtcDatetime | None = None
    freshness: Freshness
    error_code: str | None = None
    recommended_count: int = 0
    review_count: int = 0


class ConditionCheck(BaseModel):
    field: str
    status: Verdict
    reason: str


class Candidate(BaseModel):
    source: Source
    external_id: str
    title: str
    source_url: str
    application_deadline: date | None = None
    verdict: Verdict
    checks: list[ConditionCheck]
    benefit_id: str | None = None
    application_period: str | None = None
    apply_method: str | None = None
    target: str | None = None
    summary: str | None = None
    # 제출 서류 이름. None이면 수집한 자료에 서류 정보가 없다는 뜻이다.
    documents: list[str] | None = None
    recommendation_reasons: list[str] = Field(default_factory=list)


class ConsultationResponse(BaseModel):
    request_id: UUID
    status: Literal["completed", "partial"]
    answer: str
    answer_mode: AnswerMode
    sources: list[SourceResult]
    candidates: list[Candidate]
    missing_fields: list[str]
    search_queries: dict[Source, str | None] = Field(default_factory=dict)
    model_usage: list[dict[str, JsonValue]] = Field(default_factory=list)


class ChatTurnRequest(RequestModel):
    message: Annotated[StrictStr, Field(min_length=1, max_length=4000)]
    previous_turn_id: UUID | None = None
    confirmed_conditions: ConfirmedConditions | None = None


class ChatChoice(BaseModel):
    """A quick reply the chat shows as a button; pressing it sends `message` as the next turn."""

    label: str
    message: str


class ChatTurnResponse(BaseModel):
    turn_id: UUID
    kind: Literal["clarification", "results", "follow_up"]
    message: str
    choices: list[ChatChoice] = Field(default_factory=list)
    result: ConsultationResponse | None = None
    condition_updates: ConfirmedConditions | None = None
    total_count: int | None = None
    result_scope: ConsultationScope | None = None
    search_topic: str | None = None
    recommended_count: int | None = None
    review_count: int | None = None
    model_usage: list[dict[str, JsonValue]] = Field(default_factory=list)


class TraceStep(BaseModel):
    task_id: UUID
    node: Node
    status: StepStatus
    started_at: UtcDatetime
    finished_at: UtcDatetime | None = None
    error_code: str | None = None
    summary: dict[str, JsonValue] = Field(default_factory=dict)


class ConsultationTrace(BaseModel):
    request_id: UUID
    status: ConsultationStatus
    started_at: UtcDatetime
    finished_at: UtcDatetime | None = None
    steps: list[TraceStep] = Field(default_factory=list)
    sources: list[SourceResult] = Field(default_factory=list)
