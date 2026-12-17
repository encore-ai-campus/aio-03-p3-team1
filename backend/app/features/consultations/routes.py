from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from app.core.errors import ApiError, ErrorEnvelope
from app.core.database import DatabaseUnavailable
from app.features.benefits.schemas import BenefitKind, BenefitPage, BenefitSort, SOURCE_BY_KIND
from app.features.consultations.chat import TurnContext
from app.features.consultations.schemas import ConfirmedConditions, Verdict
from app.core.model_usage import usage_scope
from app.features.auth.supabase import current_user
from app.features.consultations.intake import openai_condition_draft
from app.features.consultations.schemas import (
    ChatTurnRequest, ChatTurnResponse, ConditionDraft, ConsultationRequest, ConsultationResponse, ConsultationTrace,
)


class ConsultationBenefitPage(BenefitPage):
    conditions: ConfirmedConditions
    scope: str


router = APIRouter(
    prefix="/api/v1/consultations",
    tags=["혜택 상담"],
    responses={
        401: {"model": ErrorEnvelope},
        422: {"model": ErrorEnvelope},
        500: {"model": ErrorEnvelope},
        503: {"model": ErrorEnvelope},
    },
)


@router.post("/turns", response_model=ChatTurnResponse, status_code=201)
def chat_turn(
    payload: ChatTurnRequest, request: Request, response: Response,
    user_id: Annotated[UUID, Depends(current_user)],
):
    response.headers["Cache-Control"] = "no-store"
    with usage_scope() as usage:
        result = request.app.state.consultation_chat.send(user_id, payload)
        result.model_usage = usage.snapshot()
        return result


@router.get("/turns/{turn_id}/benefits", response_model=ConsultationBenefitPage)
def chat_benefits(
    turn_id: UUID, request: Request, response: Response,
    user_id: Annotated[UUID, Depends(current_user)],
    kind: BenefitKind,
    q: Annotated[str | None, Query(max_length=200)] = None,
    category: Annotated[str | None, Query(max_length=100)] = None,
    sort: BenefitSort = "match", verdict: Verdict | None = None,
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> BenefitPage:
    response.headers["Cache-Control"] = "no-store"
    try:
        saved = request.app.state.consultation_chat.repository.turn_context(turn_id, user_id)
        if saved is None:
            raise ApiError(404, "TURN_NOT_FOUND", "상담 검색 조건을 찾을 수 없습니다.")
        context = TurnContext.model_validate(saved)
        if context.sources is None:
            raise ApiError(422, "SEARCH_NOT_COMPLETED", "검색이 완료된 상담을 선택해 주세요.")
        if context.scope != "both" and kind != context.scope:
            raise ApiError(422, "SCOPE_MISMATCH", "상담에서 검색한 혜택 구분을 선택해 주세요.")
        result = request.app.state.benefits.search(
            source=SOURCE_BY_KIND[kind],
            query=context.search_queries.get(SOURCE_BY_KIND[kind], context.topic) if q is None or q == context.topic else q,
            conditions=context.conditions, restrict_region=True,
            category=category, sort=sort, verdict=verdict, page=page, page_size=page_size,
        )
        return ConsultationBenefitPage(**result.model_dump(), conditions=context.conditions, scope=context.scope)
    except DatabaseUnavailable:
        raise ApiError(503, "BENEFITS_UNAVAILABLE", "지금은 상담 공고를 조회할 수 없습니다.") from None


@router.post("", response_model=ConsultationResponse, status_code=201)
def create_consultation(
    payload: ConsultationRequest,
    request: Request,
    response: Response,
    user_id: Annotated[UUID, Depends(current_user)],
):
    result = request.app.state.consultations.submit(user_id, payload)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post("/conditions/extract", response_model=ConditionDraft, dependencies=[Depends(current_user)])
def extract_conditions(payload: ConsultationRequest, request: Request, response: Response) -> ConditionDraft:
    response.headers["Cache-Control"] = "no-store"
    return openai_condition_draft(request.app.state.settings, payload.question, payload.confirmed_conditions)


@router.get(
    "/{request_id}/trace",
    response_model=ConsultationTrace,
    responses={404: {"model": ErrorEnvelope}},
)
def consultation_trace(
    request_id: UUID,
    request: Request,
    response: Response,
    user_id: Annotated[UUID, Depends(current_user)],
):
    result = request.app.state.consultations.trace(request_id, user_id)
    response.headers["Cache-Control"] = "no-store"
    return result
