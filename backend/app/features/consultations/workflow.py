from collections.abc import Callable, Iterator
from datetime import datetime, timezone
import logging
import hashlib
import json
from typing import TYPE_CHECKING, TypedDict
from uuid import UUID, uuid4
from time import monotonic
from app.core.model_usage import usage_scope, current_usage

from langgraph.graph import END, START, StateGraph

from app.features.consultations.agents import AgentResult, SearchPlanner, SourceSearchAgent
from app.features.consultations.conditions import Scope, consultation_scope, missing_fields, search_topic
from app.features.consultations.execution import ConsultationExecution, StepSink, WorkflowUnavailable
from app.features.consultations.decisions import (
    SearchAssignment, Supervisor, SupervisorPlan, SpecialistPlanner, Verifier, VerificationDecision,
)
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
AnswerPolicy = Callable[[list[Candidate]], bool]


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
    assignments: dict[Source, SearchAssignment]
    results: dict[Source, AgentResult]
    queries: dict[Source, str | None]
    retry_sources: list[Source]
    feedback: dict[Source, str]
    research_counts: dict[Source, int]
    review_unresolved: bool
    deadline: float
    reuse_queries: dict[Source, str | None]
    answer_needed: AnswerPolicy | None
    review_signature: str


def now() -> datetime:
    return datetime.now(timezone.utc)


def step(
    state: WorkflowState, node: Node, started_at: datetime,
    status: StepStatus = "succeeded", error_code: str | None = None, **summary,
) -> list[TraceStep]:
    previous = next((item for item in state.get("steps", []) if item.node == node), None)
    if previous:
        history = previous.summary.get("rounds", [{key: value for key, value in previous.summary.items() if key != "rounds"}])
        summary["rounds"] = [*history, dict(summary)]
    return [*[item for item in state.get("steps", []) if item.node != node], TraceStep(
        task_id=previous.task_id if previous else uuid4(), node=node, status=status, started_at=started_at, finished_at=now(),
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
        supervisor: Supervisor | None = None, specialist_planner: SpecialistPlanner | None = None,
        verifier: Verifier | None = None,
    ):
        self._personal_agent = SourceSearchAgent(catalog, "gov24", search_planner, task_planner=specialist_planner)
        self._business_agent = SourceSearchAgent(catalog, "bizinfo", search_planner, task_planner=specialist_planner)
        self._supervisor = supervisor
        self._verifier = verifier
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
        graph.add_conditional_edges("PERSONAL", self._after_personal, ["VERIFY", "BUSINESS"])
        graph.add_edge("BUSINESS", "VERIFY")
        graph.add_conditional_edges("VERIFY", self._after_verify, ["PERSONAL", "BUSINESS", "RESPONSE"])
        graph.add_edge("RESPONSE", END)
        self._graph = graph.compile()

    def __call__(
        self, request_id: UUID, request: ConsultationRequest, *, on_step: StepSink | None = None,
        reuse_queries: dict[Source, str | None] | None = None,
        answer_needed: AnswerPolicy | None = None,
    ) -> ConsultationExecution:
        with usage_scope():
            result = self._graph.invoke({"request_id": request_id, "request": request, "step_sink": on_step,
                                        "deadline": monotonic() + 60, "reuse_queries": reuse_queries or {},
                                        "answer_needed": answer_needed})
        return ConsultationExecution(result["response"], tuple(result["steps"]), result["latest_source_runs"])

    def stream_steps(self, request_id: UUID, request: ConsultationRequest) -> Iterator[TraceStep]:
        for event in self.stream_events(request_id, request):
            if isinstance(event, TraceStep):
                yield event

    def stream_events(
        self, request_id: UUID, request: ConsultationRequest,
    ) -> Iterator[TraceStep | ConsultationResponse]:
        inputs = {"request_id": request_id, "request": request, "deadline": monotonic() + 60}
        with usage_scope():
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
        assignments = {source: SearchAssignment(source=source, query=topic, purpose="확인된 사용자 목적에 맞는 공고 조회") for source in agents}
        planning_mode = "rules"
        reused = state.get("reuse_queries", {})
        if reused and set(reused) == set(agents):
            assignments = {source: SearchAssignment(source=source, query=reused[source], purpose="이전 대화에서 확인한 동일 목적의 검색 계획 재사용") for source in agents}
            planning_mode = "cache"
        elif self._supervisor:
            try:
                plan = SupervisorPlan.model_validate(self._supervisor(request, agents))
                if len(plan.assignments) != len(agents) or {item.source for item in plan.assignments} != set(agents):
                    raise ValueError("Supervisor assigned sources outside the request scope")
                assignments = {item.source: item for item in plan.assignments}
                planning_mode = "model"
            except Exception as error:
                logger.warning("Supervisor decision unavailable (%s)", type(error).__name__)
                planning_mode = "fallback"
        return {
            "scope": scope, "topic": topic, "missing_fields": missing,
            "steps": step(state, "PLAN", started, condition_fields=missing, agents=agents,
                          planning_mode=planning_mode, handoffs=[item.model_dump(mode="json") for item in assignments.values()]),
            "sources": [], "candidates": [], "latest_source_runs": {}, "database_read_count": 0,
            "assignments": assignments, "results": {}, "queries": {}, "retry_sources": [],
            "feedback": {}, "research_counts": {}, "review_unresolved": False,
            "reuse_queries": reused if planning_mode == "cache" else {},
        }

    @staticmethod
    def _after_personal(state: WorkflowState) -> str:
        if (state["scope"] == "both" and "bizinfo" not in state["results"]) or "bizinfo" in state["retry_sources"]:
            return "BUSINESS"
        return "VERIFY"

    @staticmethod
    def _after_verify(state: WorkflowState) -> str:
        if state["retry_sources"]:
            return "PERSONAL" if state["retry_sources"][0] == "gov24" else "BUSINESS"
        return "RESPONSE"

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
        source = "gov24" if node == "PERSONAL" else "bizinfo"
        assignment = state["assignments"][source]
        result = agent.run(
            assignment.query, conditions, preplanned="search_topic" in state["request"].model_fields_set,
            assignment=assignment, feedback=state["feedback"].get(source),
            reuse_decision=bool(state.get("reuse_queries")) and not state["feedback"].get(source),
            previous_result=state["results"].get(source) if source in state["retry_sources"] else None,
        )
        results = {**state["results"], source: result}
        ordered = [results[name] for name in ("gov24", "bizinfo") if name in results]
        research_counts = dict(state["research_counts"])
        if source in state["retry_sources"]:
            research_counts[source] = research_counts.get(source, 0) + 1
        data = result.source
        status: StepStatus = "succeeded"
        if data.search_status == "unavailable":
            status = "failed"
        elif data.freshness == "previous":
            status = "fallback"
        return {
            "database_read_count": state["database_read_count"] + int(result.database_read),
            "latest_source_runs": {key: value for item in ordered for key, value in item.latest_source_runs.items()},
            "candidates": [candidate for item in ordered for candidate in item.candidates],
            "sources": [item.source for item in ordered], "results": results,
            "queries": {**state["queries"], source: result.query},
            "retry_sources": [name for name in state["retry_sources"] if name != source],
            "research_counts": research_counts,
            "steps": step(
                state, node, started, status, data.error_code, candidate_count=data.candidate_count,
                agent=data.source, planning_mode=result.planning_mode,
                attempt_count=result.attempt_count, recovered=result.recovered,
                retry_error_code="DATABASE_UNAVAILABLE" if result.attempt_count > 1 else None,
                search_query=result.query, decision_reason=result.reasoning,
                research_count=research_counts.get(source, 0), feedback=state["feedback"].get(source),
                retrieval_mode=result.retrieval_mode,
                research_skipped=result.research_skipped,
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
        retry_sources = []
        feedback = dict(state["feedback"])
        missing = list(state["missing_fields"])
        action, reasoning, planning_mode = "accept", None, "rules"
        unresolved = False
        skips = []
        signature = hashlib.sha256(json.dumps({
            "queries": state["queries"], "candidates": [item.model_dump(mode="json") for item in candidates],
            "sources": [item.model_dump(mode="json") for item in state["sources"]],
        }, sort_keys=True).encode()).hexdigest()
        unchanged = bool(state["research_counts"]) and signature == state.get("review_signature")
        if unchanged:
            action, unresolved = "research", True
            reasoning = "검색어와 조회 결과가 같아 중복 조회·검증을 생략했어요."
            skips = [{"source": source, "reason": "unchanged_query"}
                     for source, result in state["results"].items() if result.research_skipped]
        elif self._verifier:
            try:
                decision = VerificationDecision.model_validate(self._verifier(
                    state["request"], candidates, state["sources"], state["queries"],
                ))
                action, reasoning, planning_mode = decision.action, decision.reasoning, "model"
                if action == "research":
                    requested = {item.source: item for item in decision.research}
                    if len(requested) != len(decision.research) or not requested:
                        raise ValueError("Invalid research assignments")
                    clarification_sources = {
                        item.source for item in candidates for check in item.checks
                        if check.status == "needs_review" and check.field in decision.missing_fields
                    }
                    policy = state.get("answer_needed")
                    pending_question = policy is not None and not policy(self._display_candidates(state))
                    for source in ("gov24", "bizinfo"):
                        if source not in requested:
                            continue
                        result = state["results"].get(source)
                        request = requested[source]
                        if source in clarification_sources or (pending_question and request.reason == "missing_aspect"):
                            skips.append({"source": source, "reason": "missing_user_facts"})
                            continue
                        if request.reason == "empty_results" and result and result.source.candidate_count > 0:
                            skips.append({"source": source, "reason": "results_not_empty"})
                            unresolved = True
                            continue
                        if (result and result.source.search_status != "unavailable"
                                and state["research_counts"].get(source, 0) < 1
                                and monotonic() < state["deadline"]):
                            retry_sources.append(source)
                            feedback[source] = requested[source].feedback
                        else:
                            skips.append({"source": source, "reason": "unavailable_or_limit"})
                            unresolved = True
                    if not retry_sources and skips and all(item["reason"] == "missing_user_facts" for item in skips):
                        action = "clarify"
                        valid = {check.field for item in candidates for check in item.checks if check.status == "needs_review"}
                        missing.extend(field for field in decision.missing_fields if field in valid and field not in missing)
                elif action == "clarify":
                    valid = {check.field for item in candidates for check in item.checks if check.status == "needs_review"}
                    missing.extend(field for field in decision.missing_fields if field in valid and field not in missing)
            except Exception as error:
                logger.warning("Verifier decision unavailable (%s)", type(error).__name__)
                planning_mode, unresolved = "fallback", True
                action, reasoning = "unavailable", "검증 모델의 판단을 완료하지 못했어요."
        error_code = ("RESEARCH_NO_PROGRESS" if unchanged else "VERIFIER_UNAVAILABLE" if planning_mode == "fallback"
                      else "RESEARCH_NOT_JUSTIFIED" if any(item["reason"] == "results_not_empty" for item in skips)
                      else "RESEARCH_LIMIT_REACHED") if unresolved else None
        return {"retry_sources": retry_sources, "feedback": feedback, "missing_fields": missing,
                "review_signature": signature,
                "review_unresolved": unresolved, "steps": step(
            state, "VERIFY", started, "fallback" if unresolved else "succeeded", error_code,
            candidate_count=len(candidates),
            match_count=sum(item.verdict == "match" for item in candidates),
            not_match_count=sum(item.verdict == "not_match" for item in candidates),
            needs_review_count=sum(item.verdict == "needs_review" for item in candidates),
            planning_mode=planning_mode, review_action=action, decision_reason=reasoning,
            handoffs=[{"source": source, "feedback": feedback[source]} for source in retry_sources],
            research_limited=unresolved,
            research_resolved=bool(state["research_counts"]) and action == "accept" and not unresolved,
            research_skips=skips,
        )}

    @staticmethod
    def _display_candidates(state: WorkflowState) -> list[Candidate]:
        return sorted(state["candidates"], key=lambda item: {"match": 0, "needs_review": 1, "not_match": 2}[item.verdict])[:6]

    def _respond(self, state: WorkflowState) -> WorkflowState:
        started = now()
        sources = state["sources"]
        candidates = self._display_candidates(state)
        answer = None
        policy = state.get("answer_needed")
        answer_skipped = bool(policy is not None and not policy(candidates))
        attempted = bool(self._answer_generator and candidates and not answer_skipped)
        if attempted:
            try:
                answer = self._answer_generator(candidates)
            except Exception as error:
                logger.warning("Consultation answer generation failed (%s)", type(error).__name__)
        mode: AnswerMode = "rag" if answer else "template"
        fallback = attempted and mode == "template"
        partial = state["review_unresolved"] or any(source.search_status == "unavailable" or source.freshness == "previous" for source in sources)
        answer = "\n".join([*source_warnings(sources), answer]) if answer else template_answer(candidates, sources)
        if candidates and state["topic"] is None:
            answer = "질문에서 구체적인 지원 분야를 확인하기 어려워 참고할 공고를 보여드려요.\n" + answer
        if state["review_unresolved"]:
            answer = "검색 검증을 충분히 완료하지 못했어요. 확인된 자료와 추가 확인이 필요한 부분을 안내해 드려요.\n" + answer
        usage = current_usage.get()
        metrics = usage.snapshot() if usage else []
        return {
            "steps": step(state, "RESPONSE", started, "fallback" if fallback else "succeeded", fallback_used=fallback,
                          model_usage=metrics, answer_skipped=answer_skipped),
            "response": ConsultationResponse(
                request_id=state["request_id"], status="partial" if partial else "completed",
                answer=answer, answer_mode=mode,
                candidates=candidates, sources=sources, missing_fields=state["missing_fields"],
                search_queries=state["queries"],
                model_usage=metrics,
            ),
        }
