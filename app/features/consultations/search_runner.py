"""A template consultation runner that answers from the collected notices.

It only searches the database; it can be replaced by the LangGraph runner later.
"""

import re
from datetime import datetime, timezone
from uuid import UUID, uuid4

from app.core.database import DatabaseUnavailable
from app.features.consultations.execution import ConsultationExecution, WorkflowUnavailable
from app.features.consultations.schemas import (
    Candidate,
    ConsultationRequest,
    ConsultationResponse,
    SourceResult,
    TraceStep,
)
from app.features.notices.repository import NoticeRepository, SearchQuery


CANDIDATES_PER_SOURCE = 5
PARTICLES = re.compile(r"(으로|에서|에게|까지|부터|이나|이랑|하고|은|는|이|가|을|를|에|의|도|로|와|과|만)$")
STOPWORDS = {
    "지원", "지원금", "혜택", "사업", "공고", "정책", "제도", "받을", "받고", "받을수", "있나요", "있어요",
    "있을까요", "있는", "알려줘", "알려주세요", "어떤", "무엇", "뭐가", "뭐", "좀", "수", "저", "제가", "나",
    "내가", "관련", "가능한", "신청", "할", "하는", "싶어요", "궁금해요", "찾아줘",
}


def question_terms(question: str, limit: int = 5) -> list[str]:
    terms = []
    for word in re.findall(r"[0-9A-Za-z가-힣]+", question):
        if word in STOPWORDS:
            continue
        stem = PARTICLES.sub("", word) if len(word) > 2 else word
        if len(stem) >= 2 and stem not in STOPWORDS:
            terms.append(stem)
    return list(dict.fromkeys(terms))[:limit]


class NoticeSearchRunner:
    def __init__(self, repository: NoticeRepository):
        self._repository = repository

    def __call__(self, request_id: UUID, payload: ConsultationRequest) -> ConsultationExecution:
        conditions = payload.confirmed_conditions
        wants_personal = conditions is None or conditions.personal is not None or conditions.business is None
        wants_business = conditions is None or conditions.business is not None or conditions.personal is None
        terms = question_terms(payload.question)

        try:
            status = self._repository.source_status()
        except DatabaseUnavailable:
            raise WorkflowUnavailable from None

        sources, candidates, steps, latest_runs = [], [], [], {}
        plan = [("gov24", "PERSONAL", "personal")] if wants_personal else []
        if wants_business:
            plan.append(("bizinfo", "BUSINESS", "business"))
        for source, node, audience in plan:
            started = datetime.now(timezone.utc)
            source_status = status.get(source)
            if source_status and source_status.latest_completed_id:
                latest_runs[source] = source_status.latest_completed_id
            published = source_status.published if source_status else None
            if published is None:
                sources.append(SourceResult(
                    source=source, search_status="unavailable", candidate_count=0,
                    freshness="unavailable", error_code="DATA_NOT_COLLECTED",
                ))
                steps.append(self._step(node, "failed", started, {"candidate_count": 0}, "DATA_NOT_COLLECTED"))
                continue

            # latest_verified only when the newest API collection for this source succeeded;
            # bulk-loaded rows with no recorded run, or a failed latest run, are "previous".
            stale = published.latest_attempt_failed or published.dataset_version_id is None
            freshness = "previous" if stale else "latest_verified"
            query = SearchQuery(
                terms=terms, match_all=False, audience=audience if source == "gov24" else None,
                sources=(source,), limit=CANDIDATES_PER_SOURCE,
            )
            try:
                total, found = self._repository.search(query)
            except DatabaseUnavailable:
                raise WorkflowUnavailable from None
            sources.append(SourceResult(
                source=source,
                search_status="ok" if found else "empty",
                candidate_count=len(found),
                dataset_version_id=published.dataset_version_id,
                collected_at=published.collected_at,
                freshness=freshness,
                error_code="LATEST_COLLECTION_FAILED" if published.latest_attempt_failed else None,
            ))
            candidates.extend(
                Candidate(
                    source=source, external_id=n.external_id, title=n.title, source_url=n.source_url,
                    application_deadline=n.deadline, verdict="needs_review", checks=[],
                )
                for n in found
            )
            steps.append(self._step(node, "fallback" if stale else "succeeded", started, {
                "candidate_count": len(found),
                "candidate_external_ids": [n.external_id for n in found],
                "fallback_used": stale,
            }))

        complete = all(s.search_status != "unavailable" for s in sources)
        return ConsultationExecution(
            response=ConsultationResponse(
                request_id=request_id,
                status="completed" if complete else "partial",
                answer=self._answer(candidates, sources),
                answer_mode="template",
                sources=sources,
                candidates=candidates,
                missing_fields=[],
            ),
            steps=tuple(steps),
            latest_source_runs=latest_runs,
        )

    @staticmethod
    def _step(node, status, started, summary, error_code=None) -> TraceStep:
        return TraceStep(
            task_id=uuid4(), node=node, status=status, started_at=started,
            finished_at=datetime.now(timezone.utc), error_code=error_code, summary=summary,
        )

    @staticmethod
    def _answer(candidates: list[Candidate], sources: list[SourceResult]) -> str:
        names = {"gov24": "정부24 혜택", "bizinfo": "기업마당 지원사업"}
        parts = []
        if candidates:
            parts.append(f"질문과 관련된 공고 {len(candidates)}건을 찾았습니다. 자격 조건은 각 공고 원문에서 확인해 주세요.")
        else:
            parts.append("질문과 관련된 공고를 찾지 못했습니다. 다른 단어로 다시 질문해 주세요.")
        for s in sources:
            if s.search_status == "unavailable":
                parts.append(f"{names[s.source]} 자료는 아직 수집되지 않아 확인하지 못했습니다.")
            elif s.error_code == "LATEST_COLLECTION_FAILED":
                parts.append(f"{names[s.source]}는 최근 수집에 실패해 이전에 수집한 자료로 찾았습니다.")
        return " ".join(parts)
