from uuid import UUID

from pydantic import AnyHttpUrl, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", env_ignore_empty=True, extra="ignore"
    )

    # 배포할 때 compose.yaml이 이미지 버전을 넣는다. 배포·복구 뒤 실제로 바뀐 버전을 확인하는 데 쓴다.
    app_version: str = "local"
    database_url: SecretStr | None = None
    supabase_url: AnyHttpUrl | None = None
    supabase_publishable_key: SecretStr | None = None
    gov24_service_key: SecretStr | None = None
    bizinfo_service_key: SecretStr | None = None
    collection_admin_token: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    openai_model: str | None = None
    openai_planning_model: str | None = None
    openai_answer_model: str | None = None
    embedding_model: str = "text-embedding-3-small"
    hybrid_search_enabled: bool = True
    hybrid_min_similarity: float = Field(default=0.30, ge=0, le=1)
    hybrid_candidate_limit: int = Field(default=60, ge=10, le=200)
    admin_user_ids: list[UUID] = Field(default_factory=list)
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"])
    database_timeout_seconds: int = Field(default=3, ge=2)
    auth_timeout_seconds: float = Field(default=5.0, gt=0)
    public_api_timeout_seconds: float = Field(default=15.0, gt=0)
