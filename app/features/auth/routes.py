from typing import Annotated

from fastapi import APIRouter, Body, Depends, Request, Response

from app.core.errors import ErrorEnvelope
from app.features.auth.schemas import (
    LoginRequest,
    LoginResponse,
    ProfileResponse,
    RefreshRequest,
    SignupRequest,
    SignupResponse,
)
from app.features.auth.supabase import bearer_token


router = APIRouter(
    prefix="/api/v1",
    tags=["인증"],
    responses={
        401: {"model": ErrorEnvelope},
        422: {"model": ErrorEnvelope},
        429: {"model": ErrorEnvelope},
        503: {"model": ErrorEnvelope},
    },
)


@router.post("/auth/login", response_model=LoginResponse)
def login(
    request: Request,
    response: Response,
    credentials: LoginRequest = Body(
        openapi_examples={
            "login": {
                "summary": "이메일 로그인 예시",
                "value": {"email": "name@example.com", "password": "ExamplePass!123"},
            },
        },
    ),
) -> LoginResponse:
    result = request.app.state.supabase_auth.login(credentials)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post("/auth/signup", response_model=SignupResponse, responses={403: {"model": ErrorEnvelope}})
def signup(
    request: Request,
    response: Response,
    credentials: SignupRequest = Body(
        openapi_examples={
            "signup": {
                "summary": "이메일 회원가입 예시",
                "value": {
                    "email": "name@example.com",
                    "password": "ExamplePass!123",
                    "display_name": "테스트 사용자",
                },
            },
        },
    ),
) -> SignupResponse:
    result = request.app.state.supabase_auth.signup(credentials)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post("/auth/refresh", response_model=LoginResponse)
def refresh(credentials: RefreshRequest, request: Request, response: Response) -> LoginResponse:
    result = request.app.state.supabase_auth.refresh(credentials.refresh_token.get_secret_value())
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post("/auth/logout", status_code=204, response_class=Response)
def logout(request: Request, token: Annotated[str, Depends(bearer_token)]) -> Response:
    request.app.state.supabase_auth.logout(token)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.get("/profile", response_model=ProfileResponse)
def profile(
    request: Request, response: Response, token: Annotated[str, Depends(bearer_token)]
) -> ProfileResponse:
    result = request.app.state.supabase_auth.profile(token)
    response.headers["Cache-Control"] = "no-store"
    return result
