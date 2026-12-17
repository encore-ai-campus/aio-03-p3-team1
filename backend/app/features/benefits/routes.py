from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from fastapi.security import HTTPAuthorizationCredentials

from app.core.database import DatabaseUnavailable
from app.core.errors import ApiError, ErrorEnvelope
from app.features.auth.supabase import bearer, unauthenticated
from app.features.benefits.typo import alternative_queries
from app.features.benefits.schemas import BenefitItem, BenefitKind, BenefitPage, BenefitSort, SOURCE_BY_KIND
from app.features.consultations.schemas import ConfirmedConditions, Source, Verdict


router = APIRouter(
    prefix="/api/v1/benefits", tags=["혜택 탐색"],
    responses={401: {"model": ErrorEnvelope}, 422: {"model": ErrorEnvelope}, 503: {"model": ErrorEnvelope}},
)


def _conditions(
    request: Request, response: Response,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> ConfirmedConditions | None:
    response.headers.append("Vary", "Authorization")
    if credentials is None:
        if "Authorization" in request.headers:
            raise unauthenticated()
        return None
    response.headers["Cache-Control"] = "private, no-store"
    user_id = request.app.state.authenticator(credentials.credentials)
    try:
        return request.app.state.user_state.get_conditions(user_id)
    except DatabaseUnavailable:
        raise _unavailable() from None


def _unavailable() -> ApiError:
    return ApiError(503, "BENEFITS_UNAVAILABLE", "지금은 공고를 조회할 수 없습니다.")


@router.get("", response_model=BenefitPage)
def list_benefits(
    request: Request,
    conditions: Annotated[ConfirmedConditions | None, Depends(_conditions)],
    source: Source | None = None,
    kind: BenefitKind | None = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    category: Annotated[str | None, Query(max_length=100)] = None,
    sort: BenefitSort = "deadline",
    verdict: Verdict | None = None,
    recommended: Annotated[bool, Query(
        description="true이고 로그인했으면 내 조건(지역·대상)으로 거르고, 조건 일치 공고를 먼저, 그 안에서 마감 임박·지역 일치·조건 키워드 순으로 정렬합니다. 마감된 공고는 뺍니다.",
    )] = False,
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> BenefitPage:
    if kind is not None:
        kind_source = SOURCE_BY_KIND[kind]
        if source is not None and source != kind_source:
            raise ApiError(422, "VALIDATION_ERROR", "혜택 구분과 데이터 출처를 확인해 주세요.")
        source = kind_source
    try:
        def search(query: str | None) -> BenefitPage:
            return request.app.state.benefits.search(
                source=source, query=query, category=category, sort=sort, page=page, page_size=page_size,
                conditions=conditions, verdict=verdict, recommend=recommended,
            )

        result = search(q)
        if result.total == 0 and q and q.strip():
            for choice in alternative_queries(q):
                corrected = search(choice)
                if corrected.total:
                    return corrected.model_copy(update={"corrected_query": choice})
        return result
    except DatabaseUnavailable:
        raise _unavailable() from None


@router.get("/{benefit_id}", response_model=BenefitItem, responses={404: {"model": ErrorEnvelope}})
def benefit_detail(
    request: Request,
    benefit_id: Annotated[str, Path(max_length=1024)],
    conditions: Annotated[ConfirmedConditions | None, Depends(_conditions)],
) -> BenefitItem:
    try:
        result = request.app.state.benefits.get(benefit_id, conditions)
    except DatabaseUnavailable:
        raise _unavailable() from None
    if result is None:
        raise ApiError(404, "BENEFIT_NOT_FOUND", "공고를 찾을 수 없습니다.")
    return result
