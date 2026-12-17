from collections.abc import Callable
from uuid import UUID

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import Settings
from app.core.database import Database
from app.core.errors import register_error_handlers
from app.features.admin.repository import PostgresAdminRepository
from app.features.admin.routes import router as admin_router
from app.features.auth.routes import router as auth_router
from app.features.auth.supabase import SupabaseAuthenticator
from app.features.collection.repository import CollectionRepository, PostgresCollectionRepository
from app.features.collection.routes import router as collection_router
from app.features.collection.service import CollectionService
from app.features.benefits.repository import PostgresBenefitCatalog
from app.features.benefits.embeddings import Embedder
from app.features.benefits.hybrid import HybridSearch
from app.features.benefits.routes import router as benefits_router
from app.features.consultations.answer import openai_answer_generator, openai_search_planner
from app.features.consultations.chat import ConsultationChat
from app.features.consultations.intake import openai_condition_draft
from app.features.consultations.locations import extract_region_reply
from app.features.consultations.decisions import AgentModels
from app.features.consultations.execution import ConsultationRunner
from app.features.consultations.repository import ConsultationRepository, PostgresConsultationRepository
from app.features.consultations.routes import router as consultations_router
from app.features.consultations.service import ConsultationService
from app.features.consultations.workflow import LangGraphConsultationRunner
from app.features.health.routes import router as health_router
from app.features.notices.repository import NoticeRepository, PostgresNoticeRepository
from app.features.notices.routes import router as notices_router
from app.features.user_state.repository import PostgresUserState
from app.features.user_state.routes import router as user_state_router


def create_app(
    *,
    settings: Settings | None = None,
    database: Database | None = None,
    authenticator: Callable[[str], UUID] | None = None,
    supabase_auth: SupabaseAuthenticator | None = None,
    repository: ConsultationRepository | None = None,
    benefits: PostgresBenefitCatalog | None = None,
    runner: ConsultationRunner | None = None,
    notice_repository: NoticeRepository | None = None,
    collection_repository: CollectionRepository | None = None,
    collection_client_factory=None,
) -> FastAPI:
    settings = settings if settings is not None else Settings()
    database = database if database is not None else Database(settings)
    app = FastAPI(
        title="혜택지킴이 AI API",
        version="0.1.0",
        openapi_tags=[
            {"name": "인증"},
            {"name": "혜택 탐색"},
            {"name": "공고 검색"},
            {"name": "혜택 상담"},
            {"name": "내 혜택"},
            {"name": "운영 관리"},
            {"name": "공고 수집"},
            {"name": "상태 확인"},
        ],
    )
    app.state.settings = settings
    app.state.database = database
    app.state.notices = PostgresNoticeRepository(database) if notice_repository is None else notice_repository
    app.state.collection = CollectionService(
        settings,
        PostgresCollectionRepository(database) if collection_repository is None else collection_repository,
        collection_client_factory,
    )
    app.state.supabase_auth = SupabaseAuthenticator(settings) if supabase_auth is None else supabase_auth
    app.state.authenticator = app.state.supabase_auth if authenticator is None else authenticator
    hybrid = HybridSearch(settings, Embedder(settings)) if settings.hybrid_search_enabled and settings.openai_api_key else None
    app.state.benefits = PostgresBenefitCatalog(database, hybrid) if benefits is None else benefits
    app.state.user_state = PostgresUserState(database)
    app.state.admin = PostgresAdminRepository(database)
    app.state.admin_user_ids = frozenset(settings.admin_user_ids)
    if runner is None and (settings.database_url is not None or benefits is not None):
        agent_models = AgentModels(settings) if settings.openai_api_key and settings.openai_model else None
        runner = LangGraphConsultationRunner(
            app.state.benefits, openai_answer_generator(settings),
            search_planner=openai_search_planner(settings),
            supervisor=agent_models.supervise if agent_models else None,
            specialist_planner=agent_models.plan_search if agent_models else None,
            verifier=agent_models.verify if agent_models else None,
        )
    consultation_repo = PostgresConsultationRepository(database) if repository is None else repository
    app.state.consultations = ConsultationService(consultation_repo, runner)
    app.state.consultation_chat = ConsultationChat(
        consultation_repo, app.state.consultations,
        lambda question, conditions: openai_condition_draft(settings, question, conditions),
        lambda message, pending: extract_region_reply(settings, message, pending),
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Authorization", "Content-Type"],
    )
    register_error_handlers(app)
    app.include_router(admin_router)
    app.include_router(auth_router)
    app.include_router(benefits_router)
    app.include_router(health_router)
    app.include_router(consultations_router)
    app.include_router(collection_router)
    app.include_router(notices_router)
    app.include_router(user_state_router)
    return app


app = create_app()
