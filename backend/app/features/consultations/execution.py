from dataclasses import dataclass, field
from typing import Callable, Literal
from uuid import UUID

from app.features.consultations.schemas import ConsultationRequest, ConsultationResponse, SourceResult, TraceStep


@dataclass
class ConsultationExecution:
    response: ConsultationResponse
    steps: tuple[TraceStep, ...] = ()
    latest_source_runs: dict[Literal["gov24", "bizinfo"], UUID] = field(default_factory=dict)


ConsultationRunner = Callable[..., ConsultationExecution]
# Receives each workflow step as soon as a node starts ("running") and when it ends.
StepSink = Callable[[TraceStep], None]


class WorkflowUnavailable(Exception):
    def __init__(self, *, steps: tuple[TraceStep, ...] = (), sources: tuple[SourceResult, ...] = ()):
        super().__init__("No consultation source could be verified")
        self.steps = steps
        self.sources = sources
