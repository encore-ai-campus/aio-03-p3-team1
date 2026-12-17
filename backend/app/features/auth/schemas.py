from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Annotated[str, StringConstraints(strip_whitespace=True, max_length=320, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")]
    password: Annotated[SecretStr, Field(min_length=1, max_length=4096)]


class SignupRequest(LoginRequest):
    password: Annotated[SecretStr, Field(min_length=8, max_length=72)]
    display_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)] | None = None


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: Annotated[SecretStr, Field(min_length=1, max_length=4096)]


class ProfileResponse(BaseModel):
    id: UUID
    email: str | None = None
    display_name: str | None = None


class LoginResponse(BaseModel):
    access_token: Annotated[str, Field(min_length=1)]
    refresh_token: Annotated[str, Field(min_length=1)]
    token_type: Literal["bearer"]
    expires_in: Annotated[int, Field(gt=0)]
    user: ProfileResponse


class SignupResponse(BaseModel):
    status: Literal["confirmation_required", "signed_in"]
    session: LoginResponse | None = None
