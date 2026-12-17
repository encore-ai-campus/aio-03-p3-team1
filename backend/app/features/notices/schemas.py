from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.features.consultations.schemas import Source, UtcDatetime


Audience = Literal["personal", "business"]
TARGET_AUDIENCE: dict[str, Audience] = {"일반": "personal", "사업자": "business"}


class SourceVersion(BaseModel):
    """What search reads for one source of public.notice."""

    source: Source
    notice_count: int
    collected_at: UtcDatetime
    dataset_version_id: UUID | None = None
    latest_attempt_failed: bool


class Notice(BaseModel):
    source: Source
    external_id: str
    title: str
    source_url: str
    agency: str | None = None
    target_text: str | None = None
    summary_text: str | None = None
    region: str | None = None
    category: str | None = None
    deadline_type: str | None = None
    deadline_text: str | None = None
    deadline: date | None = None
    audiences: list[Audience]


class NoticeSearchResult(BaseModel):
    total: int
    items: list[Notice]
    sources: list[SourceVersion]
