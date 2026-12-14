import logging
from uuid import UUID, uuid4

from app.core.database import DatabaseUnavailable
from app.core.errors import ApiError
from app.features.consultations.execution import ConsultationRunner, WorkflowUnavailable
from app.features.consultations.repository import ConsultationRepository
from app.features.consultations.schemas import ConsultationRequest, ConsultationResponse, ConsultationTrace


logger = logging.getLogger(__name__)


class ConsultationService:
    def __init__(
        self,
        repository: ConsultationRepository,
        runner: ConsultationRunner | None = None,
    ):
        self._repository = repository
        self._runner = runner

    def submit(self, user_id: UUID, payload: ConsultationRequest) -> ConsultationResponse:
        request_id = uuid4()
        try:
            self._repository.start(request_id, user_id)
        except DatabaseUnavailable:
            raise self._unavailable(request_id) from None

        try:
            if self._runner is None:
                raise WorkflowUnavailable
            execution = self._runner(request_id, payload)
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

    def _record_failure(self, request_id: UUID, code: str, failure: WorkflowUnavailable | None = None) -> None:
        try:
            self._repository.fail(request_id, code, failure)
        except Exception as exc:
            logger.error("Could not record consultation %s failure (%s)", request_id, type(exc).__name__)

    @staticmethod
    def _unavailable(request_id: UUID) -> ApiError:
        return ApiError(503, "CONSULTATION_UNAVAILABLE", "지금은 공고 상담을 실행할 수 없습니다.", request_id)
