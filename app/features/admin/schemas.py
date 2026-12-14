from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.features.consultations.schemas import Source


RunKind = Literal["collection", "consultation"]
RunStatus = Literal["running", "succeeded", "completed", "partial", "failed"]


class SourceRunStatus(BaseModel):
    source: Source
    status: Literal["succeeded", "failed", "never_run"]
    run_id: UUID | None = None
    finished_at: datetime | None = None
    last_published_at: datetime | None = None
    notice_count: int = 0
    error_code: str | None = None


class AdminOverview(BaseModel):
    collection_counts: dict[RunStatus, int]
    consultation_counts: dict[RunStatus, int]
    sources: list[SourceRunStatus]


class AdminRun(BaseModel):
    run_id: UUID
    kind: RunKind
    status: RunStatus
    started_at: datetime
    finished_at: datetime | None = None
    error_codes: list[str] = Field(default_factory=list)


class AdminRunPage(BaseModel):
    items: list[AdminRun]
    total: int
    page: int
    page_size: int


class AdminRunStep(BaseModel):
    stage: str
    status: Literal["running", "succeeded", "failed", "fallback"]
    started_at: datetime
    finished_at: datetime | None = None
    error_code: str | None = None


class AdminRunDetail(AdminRun):
    steps: list[AdminRunStep]


class AdminSystem(BaseModel):
    database_status: Literal["ready", "unavailable"]
    sources: list[SourceRunStatus]
