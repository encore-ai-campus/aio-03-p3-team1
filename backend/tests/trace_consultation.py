"""Print each completed step of the real consultation graph from the terminal."""

import argparse
import sys
from datetime import datetime, timezone
from uuid import uuid4

from psycopg import Error as PostgresError
from pydantic import ValidationError

from app.core.config import Settings
from app.core.database import Database, DatabaseUnavailable
from app.features.benefits.repository import PostgresBenefitCatalog
from app.features.benefits.embeddings import Embedder
from app.features.benefits.hybrid import HybridSearch
from app.features.benefits.schemas import KIND_BY_SOURCE, BenefitItem, BenefitPage, make_benefit_id
from app.features.consultations.agents import MAX_LOOKUP_ATTEMPTS
from app.features.consultations.decisions import AgentModels
from app.features.consultations.answer import openai_answer_generator, openai_search_planner
from app.features.consultations.conditions import prepare_conditions
from app.features.consultations.execution import WorkflowUnavailable
from app.features.consultations.schemas import ConsultationRequest, ConsultationResponse, Source, SourceResult, TraceStep
from app.features.consultations.workflow import LangGraphConsultationRunner


STEP_NAMES = {
    "PLAN": "상담 범위와 검색어 결정",
    "PERSONAL": "정부24 개인 혜택 조회",
    "BUSINESS": "기업마당 지원사업 조회",
    "VERIFY": "공고 조건 대조",
    "RESPONSE": "답변 생성",
}
SUMMARY_NAMES = {
    "candidate_count": "후보",
    "match_count": "일치",
    "not_match_count": "미충족",
    "needs_review_count": "확인 필요",
}
SAMPLE_NOTICES = {
    "gov24": ("예시 생활 지원", "https://plus.gov.kr/"),
    "bizinfo": ("예시 소상공인 디지털 지원", "https://www.bizinfo.go.kr/"),
}
PERSONAL_QUESTION = "29살 서울 관악구 구직자예요. 받을 수 있는 혜택이 있나요?"
BUSINESS_QUESTION = "서울 마포구에서 음식점을 6년째 운영하는데 키오스크 지원이 있나요?"
DEFAULT_QUESTION = "음식점을 운영하는데 키오스크 지원이 있나요?"
SIMULATIONS = (None, "recover", "fail")
SUGGESTED_MODEL = "gpt-6-luna"


class SampleCatalog:
    def __init__(self, failures: int = 0):
        self._failures = failures

    def search(self, *, source: Source, **_filters) -> BenefitPage:
        if source == "gov24" and self._failures:
            self._failures -= 1
            raise DatabaseUnavailable
        title, url = SAMPLE_NOTICES[source]
        collected_at = datetime.now(timezone.utc)
        item = BenefitItem(
            benefit_id=make_benefit_id(source, "example"),
            source=source,
            kind=KIND_BY_SOURCE[source],
            external_id="example",
            title=title,
            source_url=url,
            collected_at=collected_at,
            freshness="latest_verified",
            is_closed=False,
            verdict="needs_review",
            checks=[],
        )
        return BenefitPage(
            items=[item],
            sources=[SourceResult(
                source=source, search_status="ok", candidate_count=1,
                collected_at=collected_at, freshness="latest_verified",
            )],
            total=1,
            page=1,
            page_size=1,
        )


def print_step(number: int, step: TraceStep) -> None:
    details = [f"{label} {step.summary[key]}건" for key, label in SUMMARY_NAMES.items() if key in step.summary]
    if "agents" in step.summary:
        details.append("배정 " + ", ".join(step.summary["agents"]))
    if "agent" in step.summary:
        details.append(f"에이전트 {step.summary['agent']} · 계획 {step.summary['planning_mode']}")
        details.append(f"조회 {step.summary['attempt_count']}회")
    if "retrieval_mode" in step.summary:
        details.append(f"검색 방식 {step.summary['retrieval_mode']}")
    if step.summary.get("retry_error_code"):
        details.append(f"재시도 원인 {step.summary['retry_error_code']}")
    if step.summary.get("recovered"):
        details.append("재조회 후 검증 통과")
    if step.summary.get("research_resolved"):
        details.append("재검색 후 검증 통과")
    if step.summary.get("answer_skipped"):
        details.append("추가 조건 질문으로 답변 모델 생략")
    if step.summary.get("research_skipped"):
        details.append("같은 검색어로 중복 조회 생략")
    if step.summary.get("research_skips"):
        details.append(f"재검색 생략 사유 {step.summary['research_skips']}")
    for key, label in (("decision_reason", "판단"), ("feedback", "검증 요청"),
                       ("search_query", "검색어"), ("review_action", "검증 결정"),
                       ("research_count", "재검색 횟수"), ("handoffs", "작업 전달")):
        if step.summary.get(key) is not None:
            details.append(f"{label} {step.summary[key]}")
    if step.error_code:
        details.append(f"오류 {step.error_code}")
    if step.finished_at:
        elapsed_ms = (step.finished_at - step.started_at).total_seconds() * 1000
        details.append(f"{elapsed_ms:.1f} ms")
    print(" | ".join([f"{number:02d}. {step.node} {STEP_NAMES[step.node]}", step.status, *details]), flush=True)


def choose(prompt: str, options: tuple[str, ...], default: int = 0) -> int:
    print(f"\n{prompt}")
    for number, option in enumerate(options, start=1):
        print(f"  {number}. {option}")
    choices = {str(index + 1): index for index in range(len(options))}
    while True:
        selection = input(f"선택 [{default + 1}] ").strip() or str(default + 1)
        if selection in choices:
            return choices[selection]
        print("메뉴에 표시된 번호를 입력해 주세요.")


def interactive_request(args: argparse.Namespace) -> ConsultationRequest:
    question = (args.question or "").strip()
    if not question:
        scenario = choose("어떤 질문을 시험할까요?", ("개인 혜택 예시", "사업자 지원 예시", "직접 입력"))
        if scenario < 2:
            question = (PERSONAL_QUESTION, BUSINESS_QUESTION)[scenario]
        while not question:
            question = input("상담 질문 ").strip()

    args.database = choose("공고 데이터", ("예시 공고", "실제 DB 공고"), int(args.database)) == 1
    if args.database:
        args.simulate = None
    else:
        scenario = choose(
            "장애 시나리오", ("정상", "첫 조회 실패 후 복구", "두 번 실패 후 부분 응답"),
            SIMULATIONS.index(args.simulate),
        )
        args.simulate = SIMULATIONS[scenario]
    args.model = choose("검색 계획과 답변", ("규칙 기반", "OpenAI"), int(args.model)) == 1

    draft = prepare_conditions(question)
    print(f"\n질문 | {question}")
    print("조건 초안")
    print(draft.suggested_conditions.model_dump_json(exclude_none=True, indent=2))
    if draft.missing_fields:
        print("확인 필요 | " + ", ".join(draft.missing_fields))
    confirmed = input("이 조건을 상담에 포함할까요? [y/N] ").strip().lower() == "y"
    return ConsultationRequest(question=question, confirmed_conditions=draft.suggested_conditions if confirmed else None)


def print_result(response: ConsultationResponse) -> None:
    print(f"\nRESULT | {response.status} | {response.answer_mode}")
    print(response.answer)
    for candidate in response.candidates:
        print(f"  {candidate.benefit_id or candidate.external_id} | {candidate.verdict} | {candidate.source_url}")
    for usage in response.model_usage:
        print(f"  MODEL | {usage['role']} | {usage['model']} | calls={usage['calls']} "
              f"input={usage['input_tokens']} output={usage['output_tokens']} cache_hits={usage['cache_hits']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="랭그래프 상담 단계가 완료될 때마다 터미널에 표시합니다.")
    parser.add_argument("question", nargs="?", help="상담 질문")
    parser.add_argument("--interactive", action="store_true", help="질문, 공고 데이터, 장애, 답변 방식을 메뉴에서 선택")
    parser.add_argument("--database", action="store_true", help="예시 대신 DATABASE_URL의 공고 조회")
    parser.add_argument("--model", action="store_true", help="설정된 OpenAI 모델로 검색 계획 및 답변 생성")
    parser.add_argument(
        "--simulate", choices=("recover", "fail"), help="예시 정부24 조회의 일시 오류 또는 지속 오류 재현",
    )
    args = parser.parse_args(argv)
    if args.interactive:
        try:
            request = interactive_request(args)
        except (EOFError, KeyboardInterrupt):
            print("\n상담 테스트를 종료했어요.")
            return 0
    else:
        question = (DEFAULT_QUESTION if args.question is None else args.question).strip()
        if not question:
            parser.error("상담 질문을 입력해 주세요.")
        request = ConsultationRequest(question=question)

    if args.database and args.simulate:
        parser.error("--simulate는 예시 공고에서 실행해 주세요.")
    catalog = SampleCatalog({"recover": 1, "fail": MAX_LOOKUP_ATTEMPTS}.get(args.simulate, 0))
    settings = None
    if args.database or args.model:
        try:
            settings = Settings()
        except ValidationError:
            parser.error(".env 설정 형식을 확인해 주세요.")
    if args.database:
        if not settings or not settings.database_url:
            parser.error("--database 모드에 필요한 DATABASE_URL을 설정해 주세요.")
        hybrid = HybridSearch(settings, Embedder(settings)) if settings.hybrid_search_enabled and settings.openai_api_key else None
        catalog = PostgresBenefitCatalog(Database(settings), hybrid)

    planner, answer = None, None
    if args.model:
        if not settings or not settings.openai_api_key:
            parser.error("OpenAI 모드에 필요한 OPENAI_API_KEY를 설정해 주세요.")
        if args.interactive and not settings.openai_model:
            try:
                model = input(f"이번 실행의 OpenAI 모델 [{SUGGESTED_MODEL}] ").strip() or SUGGESTED_MODEL
            except (EOFError, KeyboardInterrupt):
                print("\n상담 테스트를 종료했어요.")
                return 0
            settings = settings.model_copy(update={"openai_model": model})
        if not settings.openai_model:
            parser.error("OpenAI 모드에 필요한 OPENAI_MODEL을 설정해 주세요.")
        planner = openai_search_planner(settings)
        answer = openai_answer_generator(settings)

    mode = "실제 공고 읽기 전용" if args.database else "예시 공고"
    answer_mode = f"OpenAI {settings.openai_model}" if args.model else "규칙 기반 계획과 기본 답변"
    print(f"START | {mode} | {answer_mode}", flush=True)
    models = AgentModels(settings) if args.model else None
    runner = LangGraphConsultationRunner(
        catalog, answer, search_planner=planner,
        supervisor=models.supervise if models else None,
        specialist_planner=models.plan_search if models else None,
        verifier=models.verify if models else None,
    )
    try:
        for number, event in enumerate(runner.stream_events(uuid4(), request), start=1):
            if isinstance(event, TraceStep):
                print_step(number, event)
            else:
                print_result(event)
    except (WorkflowUnavailable, PostgresError):
        print("FAILED | 공고 조회를 완료할 수 없어요. DB 연결 및 조회 권한을 확인해 주세요.", file=sys.stderr)
        return 1
    print("END | 상담 흐름 완료", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
