from collections.abc import Callable, Iterator
from datetime import datetime, timezone
import logging
from typing import TYPE_CHECKING, TypedDict
from uuid import UUID, uuid4

from langgraph.graph import END, START, StateGraph

from app.features.consultations.agents import SearchPlanner, SourceSearchAgent
from app.features.consultations.conditions import Scope, consultation_scope, missing_fields, search_topic
from app.features.consultations.execution import ConsultationExecution, StepSink, WorkflowUnavailable
from app.features.consultations.schemas import (
    AnswerMode,
    Candidate,
    ConfirmedConditions,
    ConsultationRequest,
    ConsultationResponse,
    Node,
    Source,
    SourceResult,
    StepStatus,
    TraceStep,
)


if TYPE_CHECKING:
    from app.features.benefits.repository import PostgresBenefitCatalog


logger = logging.getLogger(__name__)
AnswerGenerator = Callable[[list[Candidate]], str | None]


class WorkflowState(TypedDict, total=False):
    request_id: UUID
    request: ConsultationRequest
    scope: Scope
    topic: str | None
    steps: list[TraceStep]
    sources: list[SourceResult]
    candidates: list[Candidate]
    latest_source_runs: dict[Source, UUID]
    database_read_count: int
    missing_fields: list[str]
    response: ConsultationResponse
    step_sink: StepSink | None


def now() -> datetime:
    return datetime.now(timezone.utc)


def step(
    state: WorkflowState, node: Node, started_at: datetime,
    status: StepStatus = "succeeded", error_code: str | None = None, **summary,
) -> list[TraceStep]:
    return [*state.get("steps", []), TraceStep(
        task_id=uuid4(), node=node, status=status, started_at=started_at, finished_at=now(),
        error_code=error_code, summary=summary,
    )]


VERDICT_LABELS = {"match": "기본 조건 일치", "not_match": "조건 미충족", "needs_review": "추가 확인 필요"}


def source_warnings(current_sources: list[SourceResult]) -> list[str]:
    lines = []
    if all(source.search_status == "unavailable" for source in current_sources):
        lines.append("선택한 출처의 공고를 조회할 수 없었어요.")
    elif any(source.search_status == "unavailable" for source in current_sources):
        lines.append("일부 출처의 공고를 조회할 수 없었어요.")
    if any(source.freshness == "previous" for source in current_sources):
        lines.append("일부 결과에는 이전에 수집한 자료를 사용했어요.")
    return lines


def template_answer(candidates: list[Candidate], current_sources: list[SourceResult]) -> str:
    lines = source_warnings(current_sources)
    if not candidates:
        if any(source.search_status != "unavailable" for source in current_sources):
            lines.append("조회할 수 있었던 자료에서 검색 조건에 맞는 공고를 찾지 못했어요.")
        return " ".join(lines)
    lines.append("공고별 기본 조건을 확인했어요. 최종 자격과 신청 방법은 공고 원문에서 확인해 주세요.")
    lines.extend(f"- {item.title}: {VERDICT_LABELS[item.verdict]}" for item in candidates)
    return "\n".join(lines)


def report(sink: StepSink, item: TraceStep) -> None:
    try:
        sink(item)
    except Exception as error:
        # The final trace is written again when the consultation ends, so a lost live write is not fatal.
        logger.warning("Could not record consultation step %s (%s)", item.node, type(error).__name__)


def tracked(node: Node, run: Callable[[WorkflowState], WorkflowState]) -> Callable[[WorkflowState], WorkflowState]:
    """Report a node as running when it starts and with its result (or failure) when it ends."""

    def wrapper(state: WorkflowState) -> WorkflowState:
        sink = state.get("step_sink")
        if sink is None:
            return run(state)
        started = now()
        report(sink, TraceStep(task_id=uuid4(), node=node, status="running", started_at=started))
        try:
            update = run(state)
        except WorkflowUnavailable as failure:
            if failure.steps:
                report(sink, failure.steps[-1])
            raise
        except Exception:
            report(sink, TraceStep(
                task_id=uuid4(), node=node, status="failed", started_at=started, finished_at=now(),
                error_code="INTERNAL_ERROR",
            ))
            raise
        if update.get("steps"):
            report(sink, update["steps"][-1])
        return update

    return wrapper


class LangGraphConsultationRunner:
    def __init__(
        self, catalog: "PostgresBenefitCatalog", answer_generator: AnswerGenerator | None = None,
        *, search_planner: SearchPlanner | None = None,
    ):
        self._personal_agent = SourceSearchAgent(catalog, "gov24", search_planner)
        self._business_agent = SourceSearchAgent(catalog, "bizinfo", search_planner)
        self._answer_generator = answer_generator
        graph = StateGraph(WorkflowState)
        graph.add_node("PLAN", tracked("PLAN", self._plan))
        graph.add_node("PERSONAL", tracked("PERSONAL", self._personal))
        graph.add_node("BUSINESS", tracked("BUSINESS", self._business))
        graph.add_node("VERIFY", tracked("VERIFY", self._verify))
        graph.add_node("RESPONSE", tracked("RESPONSE", self._respond))
        graph.add_edge(START, "PLAN")
        graph.add_conditional_edges("PLAN", lambda state: "BUSINESS" if state["scope"] == "business" else "PERSONAL",
                                    {"BUSINESS": "BUSINESS", "PERSONAL": "PERSONAL"})
        graph.add_conditional_edges("PERSONAL", lambda state: state["scope"], {"personal": "VERIFY", "both": "BUSINESS"})
        graph.add_edge("BUSINESS", "VERIFY")
        graph.add_edge("VERIFY", "RESPONSE")
        graph.add_edge("RESPONSE", END)
        self._graph = graph.compile()

    def __call__(
        self, request_id: UUID, request: ConsultationRequest, *, on_step: StepSink | None = None,
    ) -> ConsultationExecution:
        result = self._graph.invoke({"request_id": request_id, "request": request, "step_sink": on_step})
        return ConsultationExecution(result["response"], tuple(result["steps"]), result["latest_source_runs"])

    def stream_steps(self, request_id: UUID, request: ConsultationRequest) -> Iterator[TraceStep]:
        for event in self.stream_events(request_id, request):
            if isinstance(event, TraceStep):
                yield event

    def stream_events(
        self, request_id: UUID, request: ConsultationRequest,
    ) -> Iterator[TraceStep | ConsultationResponse]:
        inputs = {"request_id": request_id, "request": request}
        for update in self._graph.stream(inputs, stream_mode="updates"):
            for state in update.values():
                if not state:
                    continue
                if state.get("steps"):
                    yield state["steps"][-1]
                if state.get("response"):
                    yield state["response"]

    def _plan(self, state: WorkflowState) -> WorkflowState:
        started = now()
        request = state["request"]
        scope = request.scope or consultation_scope(request.question)
        missing = missing_fields(request.confirmed_conditions, scope)
        agents = {"both": ["gov24", "bizinfo"], "personal": ["gov24"], "business": ["bizinfo"]}[scope]
        topic = request.search_topic if "search_topic" in request.model_fields_set else search_topic(request.question)
        return {
            "scope": scope, "topic": topic, "missing_fields": missing,
            "steps": step(state, "PLAN", started, condition_fields=missing, agents=agents),
            "sources": [], "candidates": [], "latest_source_runs": {}, "database_read_count": 0,
        }

    def _personal(self, state: WorkflowState) -> WorkflowState:
        conditions = state["request"].confirmed_conditions
        task_conditions = ConfirmedConditions(personal=conditions.personal) if conditions and conditions.personal else None
        return self._delegate(state, self._personal_agent, "PERSONAL", task_conditions)

    def _business(self, state: WorkflowState) -> WorkflowState:
        conditions = state["request"].confirmed_conditions
        task_conditions = ConfirmedConditions(business=conditions.business) if conditions and conditions.business else None
        return self._delegate(state, self._business_agent, "BUSINESS", task_conditions)

    def _delegate(
        self, state: WorkflowState, agent: SourceSearchAgent, node: Node, conditions: ConfirmedConditions | None,
    ) -> WorkflowState:
        started = now()
        result = agent.run(
            state["topic"], conditions, preplanned="search_topic" in state["request"].model_fields_set,
        )
        data = result.source
        status: StepStatus = "succeeded"
        if data.search_status == "unavailable":
            status = "failed"
        elif data.freshness == "previous":
            status = "fallback"
        return {
            "database_read_count": state["database_read_count"] + int(result.database_read),
            "latest_source_runs": {**state["latest_source_runs"], **result.latest_source_runs},
            "candidates": [*state["candidates"], *result.candidates], "sources": [*state["sources"], data],
            "steps": step(
                state, node, started, status, data.error_code, candidate_count=data.candidate_count,
                agent=data.source, planning_mode=result.planning_mode,
                attempt_count=result.attempt_count, recovered=result.recovered,
                retry_error_code="DATABASE_UNAVAILABLE" if result.attempt_count > 1 else None,
            ),
        }

    def _verify(self, state: WorkflowState) -> WorkflowState:
        started = now()
        if not state["database_read_count"]:
            raise WorkflowUnavailable(
                steps=tuple(step(state, "VERIFY", started, "failed", "NO_SOURCE_VERIFIED")),
                sources=tuple(state["sources"]),
            )
        candidates = state["candidates"]
        return {"steps": step(
            state, "VERIFY", started, candidate_count=len(candidates),
            match_count=sum(item.verdict == "match" for item in candidates),
            not_match_count=sum(item.verdict == "not_match" for item in candidates),
            needs_review_count=sum(item.verdict == "needs_review" for item in candidates),
        )}

    def _respond(self, state: WorkflowState) -> WorkflowState:
        started = now()
        sources = state["sources"]
        candidates = state["candidates"][:6]
        answer = None
        attempted = bool(self._answer_generator and candidates)
        if attempted:
            try:
                answer = self._answer_generator(candidates)
            except Exception as error:
                logger.warning("Consultation answer generation failed (%s)", type(error).__name__)
        mode: AnswerMode = "rag" if answer else "template"
        fallback = attempted and mode == "template"
        partial = any(source.search_status == "unavailable" or source.freshness == "previous" for source in sources)
        answer = "\n".join([*source_warnings(sources), answer]) if answer else template_answer(candidates, sources)
        if candidates and state["topic"] is None:
            answer = "질문에서 구체적인 지원 분야를 확인하기 어려워 참고할 공고를 보여드려요.\n" + answer
        return {
            "steps": step(state, "RESPONSE", started, "fallback" if fallback else "succeeded", fallback_used=fallback),
            "response": ConsultationResponse(
                request_id=state["request_id"], status="partial" if partial else "completed",
                answer=answer, answer_mode=mode,
                candidates=candidates, sources=sources, missing_fields=state["missing_fields"],
            ),
        }
