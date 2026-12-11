from typing import Annotated
from uuid import UUID

import httpx
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings
from app.core.errors import ApiError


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
        url = self._settings.supabase_url
        key = self._settings.supabase_publishable_key
        if url is None or key is None:
            raise auth_unavailable()

        headers = {"apikey": key.get_secret_value(), "Authorization": f"Bearer {token}"}
        get = self._client.get if self._client else httpx.get
        try:
            response = get(
                f"{str(url).rstrip('/')}/auth/v1/user",
                headers=headers,
                timeout=self._settings.auth_timeout_seconds,
            )
        except httpx.HTTPError:
            raise auth_unavailable() from None

        if response.status_code in (401, 403):
            raise unauthenticated()
        if response.status_code != 200:
            raise auth_unavailable()
        try:
            return UUID(response.json()["id"])
        except (ValueError, TypeError, KeyError, AttributeError):
            raise auth_unavailable() from None


def current_user(
    request: Request,
    authorization: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> UUID:
    if authorization is None:
        raise unauthenticated()
    return request.app.state.authenticator(authorization.credentials)
