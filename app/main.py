from collections.abc import Callable
from uuid import UUID

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import Settings
from app.core.database import Database
from app.core.errors import register_error_handlers
from app.features.auth.routes import router as auth_router
from app.features.auth.supabase import SupabaseAuthenticator
from app.features.consultations.execution import ConsultationRunner
from app.features.consultations.repository import ConsultationRepository, PostgresConsultationRepository
from app.features.consultations.routes import router as consultations_router
from app.features.consultations.service import ConsultationService
from app.features.health.routes import router as health_router


def create_app(
    *,
    settings: Settings | None = None,
    database: Database | None = None,
    authenticator: Callable[[str], UUID] | None = None,
    supabase_auth: SupabaseAuthenticator | None = None,
    repository: ConsultationRepository | None = None,
    runner: ConsultationRunner | None = None,
) -> FastAPI:
    settings = settings if settings is not None else Settings()
    database = database if database is not None else Database(settings)
    app = FastAPI(title="혜택지킴이 AI API", version="0.1.0")
    app.state.database = database
    app.state.supabase_auth = SupabaseAuthenticator(settings) if supabase_auth is None else supabase_auth
    app.state.authenticator = app.state.supabase_auth if authenticator is None else authenticator
    app.state.consultations = ConsultationService(
        PostgresConsultationRepository(database) if repository is None else repository,
        runner,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )
    register_error_handlers(app)
    app.include_router(auth_router)
    app.include_router(health_router)
    app.include_router(consultations_router)
    return app


app = create_app()
