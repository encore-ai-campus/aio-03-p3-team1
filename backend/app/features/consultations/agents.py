import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Literal, TypedDict
from uuid import UUID

from langgraph.graph import END, START, StateGraph

from app.core.database import DatabaseUnavailable
from app.features.benefits.repository import PostgresBenefitCatalog
from app.features.benefits.schemas import BenefitPage
from app.features.consultations.schemas import Candidate, ConfirmedConditions, Source, SourceResult
from app.features.consultations.decisions import SearchAssignment, SpecialistPlanner


logger = logging.getLogger(__name__)
SearchPlanner = Callable[[Source, str], str | None]
PlanningMode = Literal["model", "rules", "fallback", "cache"]
MAX_LOOKUP_ATTEMPTS = 2
SEARCH_TERM = re.compile(r"[0-9A-Za-z가-힣][0-9A-Za-z가-힣 -]{0,59}")


def document_names(documents) -> list[str] | None:
    """Papers a person hands in. Notes are not papers, and optional ones are marked as such."""
    names = [
        document.title + ("(해당되면)" if document.optional else "")
        for document in documents or [] if document.kind != "note"
    ]
    return names or None


@dataclass(frozen=True)
class AgentResult:
    source: SourceResult
    candidates: list[Candidate]
    latest_source_runs: dict[Source, UUID]
    attempt_count: int
    planning_mode: PlanningMode
    database_read: bool
    recovered: bool = False
    query: str | None = None
    reasoning: str | None = None
    retrieval_mode: str = "keyword"
    research_skipped: bool = False


class AgentState(TypedDict, total=False):
    topic: str | None
    preplanned: bool
    conditions: ConfirmedConditions | None
    query: str | None
    planning_mode: PlanningMode
    attempt_count: int
    page: BenefitPage | None
    result: AgentResult
    assignment: SearchAssignment | None
    feedback: str | None
    reasoning: str | None
    reuse_decision: bool
    previous_result: AgentResult | None


class SourceSearchAgent:
    """Plan and verify a read-only lookup within one assigned source."""

    def __init__(self, catalog: PostgresBenefitCatalog, source: Source, planner: SearchPlanner | None = None,
                 *, task_planner: SpecialistPlanner | None = None):
        self._catalog = catalog
        self._source = source
        self._planner = planner
        self._task_planner = task_planner
        graph = StateGraph(AgentState)
        graph.add_node("PLAN_SEARCH", self._plan_search)
        graph.add_node("LOOKUP", self._lookup)
        graph.add_node("VERIFY_RESULT", self._verify_result)
        graph.add_edge(START, "PLAN_SEARCH")
        graph.add_node("REUSE_RESULT", self._reuse_result)
        graph.add_conditional_edges("PLAN_SEARCH", self._after_plan, ["LOOKUP", "REUSE_RESULT"])
        graph.add_edge("REUSE_RESULT", END)
        graph.add_conditional_edges("LOOKUP", self._after_lookup, {"retry": "LOOKUP", "verify": "VERIFY_RESULT"})
        graph.add_edge("VERIFY_RESULT", END)
        self._graph = graph.compile()

    def run(
        self, topic: str | None, conditions: ConfirmedConditions | None, *, preplanned: bool = False,
        assignment: SearchAssignment | None = None, feedback: str | None = None,
        reuse_decision: bool = False,
        previous_result: AgentResult | None = None,
    ) -> AgentResult:
        return self._graph.invoke({
            "topic": topic, "conditions": conditions, "preplanned": preplanned, "attempt_count": 0,
            "assignment": assignment, "feedback": feedback,
            "reuse_decision": reuse_decision,
            "previous_result": previous_result,
        })["result"]

    @staticmethod
    def _after_plan(state: AgentState) -> str:
        previous = state.get("previous_result")
        normalize = lambda query: " ".join((query or "").casefold().split())
        if previous and normalize(previous.query) == normalize(state["query"]):
            return "REUSE_RESULT"
        return "LOOKUP"

    @staticmethod
    def _reuse_result(state: AgentState) -> AgentState:
        return {"result": replace(
            state["previous_result"], database_read=False, attempt_count=0, recovered=False,
            planning_mode=state["planning_mode"], reasoning=state.get("reasoning"), research_skipped=True,
        )}

    def _plan_search(self, state: AgentState) -> AgentState:
        topic = state["topic"]
        if state["reuse_decision"]:
            return {"query": topic, "planning_mode": "cache", "reasoning": "동일한 목적의 이전 검색 계획을 재사용하고 변경된 조건을 다시 대조해요."}
        if self._task_planner and state["assignment"]:
            try:
                decision = self._task_planner(state["assignment"], state["conditions"], state["feedback"])
                if decision.query is None or SEARCH_TERM.fullmatch(decision.query.strip()):
                    return {"query": decision.query, "planning_mode": "model", "reasoning": decision.reasoning}
            except Exception as error:
                logger.warning("%s specialist decision unavailable (%s)", self._source, type(error).__name__)
            return {"query": topic, "planning_mode": "fallback", "reasoning": "검색 판단 실패로 전달받은 검색어를 사용했어요."}
        if state["preplanned"] or not self._planner or not topic:
            return {"query": topic, "planning_mode": "rules"}
        try:
            proposed = self._planner(self._source, topic)
        except Exception as error:
            logger.warning("%s agent search planning failed (%s)", self._source, type(error).__name__)
            proposed = None
        if isinstance(proposed, str) and SEARCH_TERM.fullmatch(proposed.strip()):
            return {"query": proposed.strip(), "planning_mode": "model"}
        return {"query": topic, "planning_mode": "fallback"}

    def _lookup(self, state: AgentState) -> AgentState:
        try:
            page = self._catalog.search(
                source=self._source, query=state["query"], sort="match", page_size=6,
                conditions=state["conditions"], restrict_region=True,
            )
        except DatabaseUnavailable:
            page = None
        return {"page": page, "attempt_count": state["attempt_count"] + 1}

    @staticmethod
    def _after_lookup(state: AgentState) -> Literal["retry", "verify"]:
        if state["page"] is None and state["attempt_count"] < MAX_LOOKUP_ATTEMPTS:
            return "retry"
        return "verify"

    def _verify_result(self, state: AgentState) -> AgentState:
        page = state["page"]
        if page is None:
            return self._unavailable(state, "DATABASE_UNAVAILABLE")
        if len(page.sources) != 1 or page.sources[0].source != self._source:
            return self._unavailable(state, "SOURCE_RESULT_INVALID")

        data = page.sources[0]
        if any(item.source != self._source for item in page.items) or (
            (data.search_status == "ok") != bool(page.items)
            or data.candidate_count < len(page.items)
        ):
            return self._unavailable(state, "SOURCE_RESULT_INVALID")

        candidates = [
            Candidate(
                benefit_id=item.benefit_id, source=item.source, external_id=item.external_id,
                title=item.title, source_url=item.source_url, application_deadline=item.application_deadline,
                application_period=getattr(item, "application_period", None), apply_method=getattr(item, "apply_method", None),
                target=getattr(item, "target", None), summary=getattr(item, "summary", None),
                documents=document_names(getattr(item, "documents", None)),
                recommendation_reasons=getattr(item, "recommendation_reasons", []),
                verdict=item.verdict, checks=item.checks,
            )
            for item in page.items
        ]
        recovered = (
            state["attempt_count"] > 1
            and data.search_status in ("ok", "empty")
            and data.freshness == "latest_verified"
        )
        return {"result": AgentResult(
            source=data, candidates=candidates,
            latest_source_runs={source: value for source, value in page.latest_source_runs.items() if source == self._source},
            attempt_count=state["attempt_count"], planning_mode=state["planning_mode"],
            database_read=True, recovered=recovered,
            query=state["query"], reasoning=state.get("reasoning"),
            retrieval_mode=getattr(page, "retrieval_mode", "keyword"),
        )}

    def _unavailable(self, state: AgentState, error_code: str) -> AgentState:
        return {"result": AgentResult(
            source=SourceResult(
                source=self._source, search_status="unavailable", candidate_count=0,
                freshness="unavailable", error_code=error_code,
            ),
            candidates=[], latest_source_runs={}, attempt_count=state["attempt_count"],
            planning_mode=state["planning_mode"], database_read=state["page"] is not None,
            query=state["query"], reasoning=state.get("reasoning"),
        )}
