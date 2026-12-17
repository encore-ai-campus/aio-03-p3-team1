from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Request, Response

from app.core.database import DatabaseUnavailable
from app.core.errors import ApiError, ErrorEnvelope
from app.features.auth.supabase import current_user
from app.features.consultations.schemas import ConfirmedConditions
from app.features.user_state.schemas import BenefitState, BenefitStateList, BenefitStatePatch


def private_response(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/api/v1/me",
    tags=["내 혜택"],
    dependencies=[Depends(private_response)],
    responses={
        401: {"model": ErrorEnvelope},
        422: {"model": ErrorEnvelope},
        503: {"model": ErrorEnvelope},
    },
)

UserId = Annotated[UUID, Depends(current_user)]
BenefitId = Annotated[str, Path(min_length=1, max_length=1024, pattern=r"^[A-Za-z0-9._:-]+$")]


@router.get("/conditions", response_model=ConfirmedConditions)
def get_conditions(request: Request, user_id: UserId) -> ConfirmedConditions:
    return request.app.state.user_state.get_conditions(user_id)


@router.patch("/conditions", response_model=ConfirmedConditions)
def patch_conditions(payload: ConfirmedConditions, request: Request, user_id: UserId) -> ConfirmedConditions:
    return request.app.state.user_state.patch_conditions(user_id, payload)


@router.get("/benefits", response_model=BenefitStateList)
def list_benefits(
    request: Request, user_id: UserId, saved: bool | None = None, planned: bool | None = None,
) -> BenefitStateList:
    items = request.app.state.user_state.list_benefits(user_id, saved=saved, planned=planned)
    return BenefitStateList(items=items)


@router.patch("/benefits/{benefit_id}", response_model=BenefitState, responses={404: {"model": ErrorEnvelope}})
def patch_benefit(
    benefit_id: BenefitId, payload: BenefitStatePatch, request: Request, user_id: UserId,
) -> BenefitState:
    if payload.enables_any_state:
        try:
            benefit = request.app.state.benefits.get(benefit_id)
        except DatabaseUnavailable:
            raise ApiError(503, "BENEFITS_UNAVAILABLE", "지금은 혜택 공고를 조회할 수 없습니다.") from None
        if benefit is None:
            raise ApiError(404, "BENEFIT_NOT_FOUND", "혜택 공고를 찾을 수 없습니다.")

        selected_docs = {document_id for document_id, checked in payload.document_checks.items() if checked}
        if selected_docs.difference(document.id for document in benefit.documents):
            raise ApiError(422, "UNKNOWN_DOCUMENT", "공고에 있는 준비 서류인지 확인해 주세요.")

    return request.app.state.user_state.patch_benefit(user_id, benefit_id, payload)
