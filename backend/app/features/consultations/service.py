import inspect
import logging
from collections.abc import Callable
from uuid import UUID, uuid4

from app.core.database import DatabaseUnavailable
from app.core.errors import ApiError
from app.features.consultations.execution import ConsultationRunner, WorkflowUnavailable
from app.features.consultations.repository import ConsultationRepository
from app.features.consultations.schemas import Candidate, ConsultationRequest, ConsultationResponse, ConsultationTrace, TraceStep


logger = logging.getLogger(__name__)


class ConsultationService:
    def __init__(
        self,
        repository: ConsultationRepository,
        runner: ConsultationRunner | None = None,
    ):
        self._repository = repository
        self._runner = runner
        self._live_steps = runner is not None and "on_step" in inspect.signature(runner).parameters
        self._reuse_plans = runner is not None and "reuse_queries" in inspect.signature(runner).parameters
        self._answer_policy = runner is not None and "answer_needed" in inspect.signature(runner).parameters

    def submit(self, user_id: UUID, payload: ConsultationRequest, *, reuse_queries: dict | None = None,
               answer_needed: Callable[[list[Candidate]], bool] | None = None) -> ConsultationResponse:
        request_id = uuid4()
        try:
            self._repository.start(request_id, user_id)
        except DatabaseUnavailable:
            raise self._unavailable(request_id) from None

        try:
            if self._runner is None:
                raise WorkflowUnavailable
            options = {}
            if self._live_steps:
                options["on_step"] = lambda item: self._save_step(request_id, item)
            if self._reuse_plans and reuse_queries:
                options["reuse_queries"] = reuse_queries
            if self._answer_policy and answer_needed is not None:
                options["answer_needed"] = answer_needed
            execution = self._runner(request_id, payload, **options)
            result = execution.response
            if result.request_id != request_id:
                raise ValueError("Workflow returned a different request ID")
            self._repository.finish(execution)
            return result
        except (WorkflowUnavailable, DatabaseUnavailable) as exc:
            failure = exc if isinstance(exc, WorkflowUnavailable) else None
            self._record_failure(request_id, "CONSULTATION_UNAVAILABLE", failure)
            raise self._unavailable(request_id) from None
        except Exception as exc:
            logger.error("Consultation %s failed (%s)", request_id, type(exc).__name__)
            self._record_failure(request_id, "INTERNAL_ERROR")
            raise ApiError(500, "INTERNAL_ERROR", "상담 처리 중 오류가 발생했습니다.", request_id) from None

    def trace(self, request_id: UUID, user_id: UUID) -> ConsultationTrace:
        try:
            result = self._repository.trace(request_id, user_id)
        except DatabaseUnavailable:
            raise ApiError(503, "CONSULTATION_UNAVAILABLE", "지금은 상담 기록을 조회할 수 없습니다.") from None
        if result is None:
            raise ApiError(404, "CONSULTATION_NOT_FOUND", "상담 기록을 찾을 수 없습니다.")
        return result

    def _save_step(self, request_id: UUID, item: TraceStep) -> None:
        """Store a step as soon as it happens, so a run that fails midway still has its trace."""
        self._repository.save_step(request_id, item)

    def _record_failure(self, request_id: UUID, code: str, failure: WorkflowUnavailable | None = None) -> None:
        try:
            self._repository.fail(request_id, code, failure)
        except Exception as exc:
            logger.error("Could not record consultation %s failure (%s)", request_id, type(exc).__name__)

    @staticmethod
    def _unavailable(request_id: UUID) -> ApiError:
        return ApiError(503, "CONSULTATION_UNAVAILABLE", "지금은 공고 상담을 실행할 수 없습니다.", request_id)
