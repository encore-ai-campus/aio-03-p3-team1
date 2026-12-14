from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response

from app.core.errors import ErrorEnvelope
from app.features.auth.supabase import current_user
from app.features.consultations.intake import openai_condition_draft
from app.features.consultations.schemas import (
    ChatTurnRequest, ChatTurnResponse, ConditionDraft, ConsultationRequest, ConsultationResponse, ConsultationTrace,
)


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
    return request.app.state.consultation_chat.send(user_id, payload)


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
