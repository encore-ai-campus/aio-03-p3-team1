import hmac
from typing import Annotated

from fastapi import APIRouter, Body, Header, Request

from app.core.errors import ApiError, ErrorEnvelope
from app.features.collection.schemas import CollectionRequest, CollectionResult


router = APIRouter(
    prefix="/api/v1/collections",
    tags=["공고 수집"],
    responses={
        401: {"model": ErrorEnvelope},
        409: {"model": ErrorEnvelope},
        422: {"model": ErrorEnvelope},
        503: {"model": ErrorEnvelope},
    },
)


def _require_admin(request: Request, token: str | None) -> None:
    expected = request.app.state.settings.collection_admin_token
    if expected is None or not expected.get_secret_value():
        raise ApiError(503, "COLLECTION_DISABLED", "수집 실행 토큰이 설정되지 않았습니다.")
    if token is None or not hmac.compare_digest(token.encode(), expected.get_secret_value().encode()):
        raise ApiError(401, "COLLECTION_FORBIDDEN", "수집 실행 권한이 없습니다.")


@router.post("", response_model=CollectionResult, status_code=201)
def run_collection(
    request: Request,
    x_collection_token: Annotated[str | None, Header()] = None,
    payload: Annotated[CollectionRequest | None, Body()] = None,
):
    """정부24·기업마당에서 몇 페이지를 읽어 출처별 공고 스냅샷을 새로 게시합니다.

    실패한 출처는 이전에 게시된 스냅샷이 그대로 검색에 쓰입니다.
    """
    _require_admin(request, x_collection_token)
    return request.app.state.collection.collect(payload or CollectionRequest())
