from base64 import urlsafe_b64decode, urlsafe_b64encode
from datetime import date
import logging
from typing import Literal, cast, get_args
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.features.consultations.schemas import ConditionCheck, Freshness, Source, SourceResult, UtcDatetime, Verdict


BenefitKind = Literal["personal", "business"]
BenefitSort = Literal["deadline", "name", "match"]
SOURCE_BY_KIND: dict[BenefitKind, Source] = {"personal": "gov24", "business": "bizinfo"}
KIND_BY_SOURCE: dict[Source, BenefitKind] = {source: kind for kind, source in SOURCE_BY_KIND.items()}


def make_benefit_id(source: Source, external_id: str) -> str:
    encoded_id = urlsafe_b64encode(external_id.encode()).decode().rstrip("=")
    return f"{source}.{encoded_id}"


def parse_benefit_id(benefit_id: str) -> tuple[Source, str] | None:
    source, _, encoded_id = benefit_id.partition(".")
    if source not in KIND_BY_SOURCE or not encoded_id or len(benefit_id) > 1024:
        return None
    try:
        external_id = urlsafe_b64decode(encoded_id + "=" * (-len(encoded_id) % 4)).decode()
    except ValueError:
        return None
    typed_source = cast(Source, source)
    if not external_id or "\x00" in external_id or make_benefit_id(typed_source, external_id) != benefit_id:
        return None
    return typed_source, external_id


logger = logging.getLogger(__name__)
DocumentKind = Literal["submit", "official", "consent", "note", "form"]
DOCUMENT_KINDS = frozenset(get_args(DocumentKind))
_reported_kinds: set[str] = set()


class BenefitDocument(BaseModel):
    id: str
    title: str
    # submit: 직접 제출 · official: 공무원이 확인 · consent: 본인 동의 후 확인 · note: 서류가 아닌 유의사항 · form: 기업마당 첨부 서식(url로 내려받기)
    kind: DocumentKind = "submit"
    group: str | None = None
    # 해당되는 사람만 내는 서류("(카드결제인 경우) …", "추가 제출서류" 묶음 등)
    optional: bool = False
    url: str | None = None

    @field_validator("kind", mode="before")
    @classmethod
    def unknown_kind_is_submitted(cls, value: object) -> object:
        """Read a kind this API does not know (for example one added by a newer loader) as a document to submit.

        Stored notice data can come from a newer or older loader; one unknown value must not fail
        the whole list, and "submit" is the safe reading because the screen then asks for the paper.
        """
        if value in DOCUMENT_KINDS:
            return value
        label = str(value)[:30]
        if label not in _reported_kinds:
            _reported_kinds.add(label)
            logger.warning("Unknown document kind %r is read as submit", label)
        return "submit"


class BenefitItem(BaseModel):
    benefit_id: str
    source: Source
    kind: BenefitKind
    external_id: str
    title: str
    source_url: str
    agency: str | None = None
    agency_type: str | None = None
    summary: str | None = None
    target: str | None = None
    category: str | None = None
    region: str | None = None
    application_period: str | None = None
    apply_method: str | None = None
    apply_url: str | None = None
    deadline_type: str | None = None
    application_deadline: date | None = None
    source_updated_at: UtcDatetime | None = None
    collected_at: UtcDatetime
    freshness: Freshness
    is_closed: bool
    archived: bool = False
    documents: list[BenefitDocument] = Field(default_factory=list)
    verdict: Verdict
    checks: list[ConditionCheck]
    recommendation_reasons: list[str] = Field(default_factory=list)


class BenefitPage(BaseModel):
    items: list[BenefitItem]
    sources: list[SourceResult]
    total: int
    page: int
    page_size: int
    latest_source_runs: dict[Source, UUID] = Field(default_factory=dict, exclude=True)
    recommended_count: int = 0
    review_count: int = 0
    retrieval_mode: Literal["keyword", "hybrid"] = "keyword"
    # 입력한 검색어로는 0건이라 대신 찾은 검색어
    corrected_query: str | None = None
