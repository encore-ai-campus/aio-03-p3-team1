from typing import Annotated
from uuid import UUID

import httpx
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import ValidationError

from app.core.config import Settings
from app.core.errors import ApiError
from app.features.auth.schemas import LoginRequest, LoginResponse, ProfileResponse, SignupRequest, SignupResponse


bearer = HTTPBearer(auto_error=False)


def unauthenticated() -> ApiError:
    return ApiError(401, "UNAUTHENTICATED", "유효한 로그인 토큰이 필요합니다.")


def auth_unavailable() -> ApiError:
    return ApiError(503, "AUTH_UNAVAILABLE", "지금은 로그인 상태를 확인할 수 없습니다.")


class SupabaseAuthenticator:
    def __init__(self, settings: Settings, client: httpx.Client | None = None):
        self._settings = settings
        self._client = client

    def __call__(self, token: str) -> UUID:
        return self.profile(token).id

    def login(self, credentials: LoginRequest) -> LoginResponse:
        response = self._request(
            "POST",
            "/token",
            params={"grant_type": "password"},
            json={
                "email": credentials.email,
                "password": credentials.password.get_secret_value(),
            },
        )
        if response.status_code in (400, 401, 403, 422):
            raise ApiError(401, "INVALID_CREDENTIALS", "이메일과 비밀번호 또는 이메일 인증 상태를 확인해 주세요.")
        self._check_available(response)
        return self._session(response)

    def signup(self, credentials: SignupRequest) -> SignupResponse:
        body = {
            "email": credentials.email,
            "password": credentials.password.get_secret_value(),
        }
        if credentials.display_name is not None:
            body["data"] = {"full_name": credentials.display_name}
        response = self._request("POST", "/signup", json=body)
        if response.status_code in (400, 403, 422):
            try:
                error = response.json()
            except ValueError:
                error = None
            if isinstance(error, dict) and error.get("code") in ("signup_disabled", "email_provider_disabled"):
                raise ApiError(403, "SIGNUP_DISABLED", "현재 이메일 회원가입이 비활성화되어 있습니다.")
            raise ApiError(422, "SIGNUP_REJECTED", "이메일, 비밀번호 정책 또는 기존 가입 여부를 확인해 주세요.")
        self._check_available(response)
        try:
            payload = response.json()
            if not isinstance(payload, dict):
                raise ValueError("Invalid signup payload")
            if "access_token" in payload or "refresh_token" in payload:
                return SignupResponse(status="signed_in", session=self._parse_session(payload))
            self._profile(payload)
        except (ValueError, TypeError, KeyError):
            raise auth_unavailable() from None
        return SignupResponse(status="confirmation_required")

    def refresh(self, refresh_token: str) -> LoginResponse:
        response = self._request(
            "POST", "/token",
            params={"grant_type": "refresh_token"},
            json={"refresh_token": refresh_token},
        )
        if response.status_code in (400, 401, 403, 404, 422):
            raise ApiError(401, "INVALID_REFRESH_TOKEN", "세션을 갱신할 수 없습니다. 다시 로그인해 주세요.")
        self._check_available(response)
        return self._session(response)

    def logout(self, token: str) -> None:
        response = self._request("POST", "/logout", params={"scope": "local"}, token=token)
        if response.status_code in (401, 403):
            raise unauthenticated()
        self._check_available(response, expected_status=204)

    def _session(self, response: httpx.Response) -> LoginResponse:
        try:
            return self._parse_session(response.json())
        except (ValueError, TypeError, KeyError):
            raise auth_unavailable() from None

    def _parse_session(self, payload: dict) -> LoginResponse:
        user = self._profile(payload["user"])
        return LoginResponse.model_validate({**payload, "user": user})

    def profile(self, token: str) -> ProfileResponse:
        response = self._request("GET", "/user", token=token)
        if response.status_code in (401, 403):
            raise unauthenticated()
        self._check_available(response)
        try:
            return self._profile(response.json())
        except (ValidationError, ValueError, TypeError, KeyError):
            raise auth_unavailable() from None

    @staticmethod
    def _profile(payload: dict) -> ProfileResponse:
        if not isinstance(payload, dict):
            raise ValueError("Invalid user payload")
        metadata = payload.get("user_metadata")
        display_name = None
        if isinstance(metadata, dict):
            for field in ("full_name", "name"):
                name = metadata.get(field)
                if isinstance(name, str) and name.strip():
                    display_name = name.strip()
                    break
        return ProfileResponse(id=payload["id"], email=payload.get("email"), display_name=display_name)

    @staticmethod
    def _check_available(response: httpx.Response, expected_status: int = 200) -> None:
        if response.status_code == 429:
            raise ApiError(429, "AUTH_RATE_LIMITED", "요청이 많습니다. 잠시 후 다시 시도해 주세요.")
        if response.status_code != expected_status:
            raise auth_unavailable()

    def _request(self, method: str, path: str, *, token: str | None = None, **kwargs) -> httpx.Response:
        url = self._settings.supabase_url
        key = self._settings.supabase_publishable_key
        if url is None or key is None:
            raise auth_unavailable()

        headers = {"apikey": key.get_secret_value()}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        send = self._client.request if self._client is not None else httpx.request
        try:
            return send(
                method,
                f"{str(url).rstrip('/')}/auth/v1{path}",
                headers=headers,
                timeout=self._settings.auth_timeout_seconds,
                follow_redirects=False,
                **kwargs,
            )
        except httpx.HTTPError:
            raise auth_unavailable() from None


def bearer_token(
    authorization: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> str:
    if authorization is None:
        raise unauthenticated()
    return authorization.credentials


def current_user(request: Request, token: Annotated[str, Depends(bearer_token)]) -> UUID:
    return request.app.state.authenticator(token)
