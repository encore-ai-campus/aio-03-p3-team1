from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from app.core.errors import ApiError, ErrorEnvelope
from app.features.admin.schemas import AdminOverview, AdminRunDetail, AdminRunPage, AdminSystem, RunKind, RunStatus
from app.features.auth.supabase import current_user


def require_admin(request: Request, response: Response, user_id: Annotated[UUID, Depends(current_user)]) -> None:
    if user_id not in request.app.state.admin_user_ids:
        raise ApiError(403, "ADMIN_REQUIRED", "관리자 권한이 필요합니다.")
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/api/v1/admin",
    tags=["운영 관리"],
    dependencies=[Depends(require_admin)],
    responses={
        401: {"model": ErrorEnvelope},
        403: {"model": ErrorEnvelope},
        422: {"model": ErrorEnvelope},
        503: {"model": ErrorEnvelope},
    },
)


@router.get("/overview", response_model=AdminOverview)
def admin_overview(request: Request) -> AdminOverview:
    return request.app.state.admin.overview()


@router.get("/runs", response_model=AdminRunPage)
def admin_runs(
    request: Request,
    kind: RunKind | None = None,
    status: RunStatus | None = None,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> AdminRunPage:
    return request.app.state.admin.list_runs(kind=kind, status=status, page=page, page_size=page_size)


@router.get("/runs/{run_id}", response_model=AdminRunDetail, responses={404: {"model": ErrorEnvelope}})
def admin_run(run_id: UUID, request: Request) -> AdminRunDetail:
    run = request.app.state.admin.get_run(run_id)
    if run is None:
        raise ApiError(404, "ADMIN_RUN_NOT_FOUND", "실행 기록을 찾을 수 없습니다.")
    return run


@router.get("/system", response_model=AdminSystem)
def admin_system(request: Request) -> AdminSystem:
    return request.app.state.admin.system()
