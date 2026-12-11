from dataclasses import dataclass, field
from typing import Callable, Literal
from uuid import UUID

from app.features.consultations.schemas import ConsultationRequest, ConsultationResponse, TraceStep


@dataclass
class ConsultationExecution:
    response: ConsultationResponse
    steps: tuple[TraceStep, ...] = ()
    latest_source_runs: dict[Literal["gov24", "bizinfo"], UUID] = field(default_factory=dict)


ConsultationRunner = Callable[[UUID, ConsultationRequest], ConsultationExecution]


class WorkflowUnavailable(Exception):
    pass
