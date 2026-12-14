from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request

from app.core.database import DatabaseUnavailable
from app.core.errors import ApiError, ErrorEnvelope
from app.features.notices.repository import SearchQuery, split_terms
from app.features.notices.schemas import TARGET_AUDIENCE, NoticeSearchResult


router = APIRouter(
    prefix="/api/v1/notices",
    tags=["공고 검색"],
    responses={422: {"model": ErrorEnvelope}, 503: {"model": ErrorEnvelope}},
)


@router.get("", response_model=NoticeSearchResult)
def search_notices(
    request: Request,
    keyword: Annotated[str | None, Query(max_length=100, description="공백으로 나눈 단어를 모두 포함하는 공고")] = None,
    target: Annotated[Literal["일반", "사업자"] | None, Query(description="일반(개인·가구) 또는 사업자")] = None,
    source: Annotated[Literal["gov24", "bizinfo"] | None, Query()] = None,
    include_closed: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
):
    """public.notice에서 검색합니다. 외부 API는 호출하지 않습니다.

    `sources`는 출처별 건수, 마지막 적재 시각, 최근 수집 실패 여부입니다.
    """
    repository = request.app.state.notices
    query = SearchQuery(
        terms=split_terms(keyword),
        audience=TARGET_AUDIENCE[target] if target else None,
        sources=(source,) if source else ("gov24", "bizinfo"),
        include_closed=include_closed,
        limit=limit,
        offset=offset,
    )
    try:
        status = repository.source_status()
        total, items = repository.search(query)
    except DatabaseUnavailable:
        raise ApiError(503, "SEARCH_UNAVAILABLE", "지금은 공고를 검색할 수 없습니다.") from None
    versions = [s.published for name, s in status.items() if s.published and name in query.sources]
    return NoticeSearchResult(total=total, items=items, sources=versions)
