from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.features.collection.public_api import Source


class CollectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sources: list[Source] = Field(default_factory=lambda: ["gov24", "bizinfo"], min_length=1)
    pages: int = Field(default=2, ge=1, le=5, description="출처별로 읽을 페이지 수")
    per_page: int = Field(default=50, ge=1, le=100, description="페이지당 건수")
    github_run_id: int | None = Field(default=None, gt=0)
    github_run_attempt: int | None = Field(default=None, gt=0)


class SourceCollectionResult(BaseModel):
    source: Source
    source_run_id: UUID
    status: Literal["succeeded", "failed"]
    fetched_count: int
    notice_count: int
    skipped_count: int
    error_code: str | None = None


class CollectionResult(BaseModel):
    run_id: UUID
    status: Literal["succeeded", "partial", "failed"]
    sources: list[SourceCollectionResult]
