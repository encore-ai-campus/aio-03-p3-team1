from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from uuid import UUID

from app.core.config import Settings
from app.features.consultations.decisions import (
    AgentModels, ResearchRequest, SearchAssignment, SearchDecision, SupervisorPlan, VerificationDecision,
)
from app.features.consultations.repository import trace_summary
from app.features.consultations.schemas import ConsultationRequest
from app.features.consultations.workflow import LangGraphConsultationRunner
from test_consultation_workflow import Catalog
from tests.test_api import AUTH, OWNER, MemoryRepository, TestApiClient
from test_consultation_chat import TurnRepository
from app.main import create_app
from app.features.benefits.schemas import BenefitPage


def supervisor(request, sources):
    return SupervisorPlan(assignments=[
        SearchAssignment(source=source, query="구직", purpose="사용자 목적에 맞는 취업 지원 탐색")
        for source in sources
    ])


def accept():
    return VerificationDecision(action="accept", reasoning="조회 근거가 사용자 목적에 맞음", research=[], missing_fields=[])


def research(source="gov24"):
    return VerificationDecision(
        action="research", reasoning="직업훈련 분야가 빠져 있어 재검색 필요",
        research=[ResearchRequest(source=source, feedback="직업훈련 공고를 중심으로 다시 찾아주세요.")],
        missing_fields=[],
    )


def changing_specialist(assignment, conditions, feedback):
    return SearchDecision(query="직업훈련" if feedback else "구직", reasoning="검증 요청에 맞춰 검색어 변경")


class MultiAgentTests(TestCase):
    def test_research_only_repeats_requested_source_and_keeps_other_results(self):
        class BothCatalog(Catalog):
            def search(self, **kwargs):
                source = kwargs["source"]
                page = super().search(**kwargs)
                if source == "bizinfo":
                    page.items = [SimpleNamespace(
                        benefit_id="bizinfo.Mg", source="bizinfo", external_id="2", title="사업자 지원",
                        source_url="https://www.bizinfo.go.kr/example", application_deadline=None,
                        verdict="needs_review", checks=[],
                    )]
                    page.sources[0] = page.sources[0].model_copy(update={
                        "search_status": "ok", "candidate_count": 1, "freshness": "latest_verified",
                    })
                return page

        catalog, reviews = BothCatalog(), []

        def verify(*args):
            reviews.append(1)
            return research() if len(reviews) == 1 else accept()

        result = LangGraphConsultationRunner(catalog, supervisor=supervisor, verifier=verify,
                                            specialist_planner=changing_specialist)(
            UUID(int=6), ConsultationRequest(question="개인과 사업자 지원", scope="both"),
        )
        self.assertEqual([call[0] for call in catalog.calls], ["gov24", "bizinfo", "gov24"])
        self.assertEqual(len(result.response.candidates), 2)
        self.assertEqual({item.source for item in result.response.sources}, {"gov24", "bizinfo"})

    def test_explore_reuses_final_specialist_query(self):
        catalog, repo = Catalog(), TurnRepository()
        runner = LangGraphConsultationRunner(
            catalog, supervisor=supervisor,
            specialist_planner=lambda *args: SearchDecision(query="면접", reasoning="면접 준비 지원"),
            verifier=lambda *args: accept(),
        )
        client = TestApiClient(create_app(
            settings=Settings(_env_file=None), repository=repo, runner=runner, benefits=catalog,
            authenticator=lambda token: OWNER,
        ))
        turn = client.post("/api/v1/consultations/turns", headers=AUTH, json={
            "message": "구직 지원 찾아줘",
            "confirmed_conditions": {"personal": {"age_years": 29, "residence": "서울", "employment_status": "seeking"}},
        }).json()
        calls = []

        def search(**kwargs):
            calls.append(kwargs)
            return BenefitPage(items=[], sources=[], total=0, page=1, page_size=20)

        client.app.state.benefits = SimpleNamespace(search=search)
        response = client.get(
            f"/api/v1/consultations/turns/{turn['turn_id']}/benefits?kind=personal&q=구직", headers=AUTH,
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(calls[0]["query"], "면접")

    def test_verifier_hands_work_back_and_specialist_changes_strategy(self):
        catalog = Catalog()
        specialist_calls, review_queries = [], []

        def specialist(assignment, conditions, feedback):
            specialist_calls.append((assignment, conditions, feedback))
            return SearchDecision(query="직업훈련" if feedback else "구직", reasoning="검증 피드백을 검색어에 반영")

        def verify(request, candidates, sources, queries):
            review_queries.append(dict(queries))
            return research() if len(review_queries) == 1 else accept()

        runner = LangGraphConsultationRunner(
            catalog, supervisor=supervisor, specialist_planner=specialist, verifier=verify,
        )
        execution = runner(UUID(int=1), ConsultationRequest(
            question="취업 지원 찾아줘", scope="personal", search_topic="구직",
            confirmed_conditions={"personal": {"residence": "서울", "age_years": 29}},
        ))
        self.assertEqual([call[1] for call in catalog.calls], ["구직", "직업훈련"])
        self.assertIsNotNone(specialist_calls[1][2])
        self.assertIsNone(specialist_calls[1][1].business)
        self.assertEqual(execution.response.search_queries, {"gov24": "직업훈련"})
        self.assertEqual(len(execution.response.candidates), 1)
        steps = {step.node: trace_summary(step.summary) for step in execution.steps}
        self.assertEqual(steps["PLAN"]["planning_mode"], "model")
        self.assertEqual([item["search_query"] for item in steps["PERSONAL"]["rounds"]], ["구직", "직업훈련"])
        self.assertEqual([item["review_action"] for item in steps["VERIFY"]["rounds"]], ["research", "accept"])
        self.assertTrue(steps["VERIFY"]["research_resolved"])

    def test_research_loop_stops_at_limit(self):
        catalog = Catalog()
        runner = LangGraphConsultationRunner(
            catalog, supervisor=supervisor,
            specialist_planner=changing_specialist,
            verifier=lambda *args: research(),
        )
        execution = runner(UUID(int=2), ConsultationRequest(question="구직 지원", scope="personal"))
        self.assertEqual(len(catalog.calls), 2)
        self.assertEqual(execution.response.status, "partial")
        self.assertTrue(next(step for step in execution.steps if step.node == "VERIFY").summary["research_limited"])

    def test_missing_user_facts_do_not_trigger_research(self):
        catalog = Catalog()
        decision = VerificationDecision(
            action="clarify", reasoning="공고의 추가 자격은 사용자 확인이 필요함",
            research=[], missing_fields=["income_code"],
        )
        runner = LangGraphConsultationRunner(catalog, supervisor=supervisor, verifier=lambda *args: decision)
        runner(UUID(int=3), ConsultationRequest(question="지원", scope="personal"))
        self.assertEqual(len(catalog.calls), 1)

    def test_verifier_outage_uses_verified_data_with_partial_status(self):
        catalog = Catalog()

        def fail(*args):
            raise TimeoutError()

        result = LangGraphConsultationRunner(catalog, verifier=fail)(
            UUID(int=4), ConsultationRequest(question="구직 지원"),
        )
        self.assertEqual(result.response.status, "partial")
        self.assertEqual(len(result.response.candidates), 1)
        self.assertEqual(len(catalog.calls), 1)

    def test_supervisor_cannot_expand_user_approved_scope(self):
        def invalid(*args):
            return SupervisorPlan(assignments=[SearchAssignment(source="bizinfo", query="창업", purpose="사업자 검색")])

        catalog = Catalog()
        result = LangGraphConsultationRunner(catalog, supervisor=invalid)(
            UUID(int=5), ConsultationRequest(question="구직 지원", scope="personal"),
        )
        self.assertEqual([call[0] for call in catalog.calls], ["gov24"])
        self.assertEqual(result.steps[0].summary["planning_mode"], "fallback")

    def test_live_trace_keeps_completed_research_rounds(self):
        catalog, repo, reviews = Catalog(), MemoryRepository(), []

        def verify(*args):
            reviews.append(1)
            return research() if len(reviews) == 1 else accept()

        runner = LangGraphConsultationRunner(catalog, supervisor=supervisor, verifier=verify,
                                            specialist_planner=changing_specialist)
        client = TestApiClient(create_app(
            settings=Settings(_env_file=None), repository=repo, runner=runner,
            authenticator=lambda token: OWNER,
        ))
        result = client.post("/api/v1/consultations", json={"question": "구직 지원", "scope": "personal"}, headers=AUTH)
        self.assertEqual(result.status_code, 201, result.text)
        trace = client.get(f"/api/v1/consultations/{result.json()['request_id']}/trace", headers=AUTH).json()
        verify_step = next(step for step in trace["steps"] if step["node"] == "VERIFY")
        self.assertEqual([item["review_action"] for item in verify_step["summary"]["rounds"]], ["research", "accept"])


class AgentRoleCallsTests(TestCase):
    def test_roles_use_separate_llm_instructions_and_typed_decisions(self):
        models = AgentModels(Settings(_env_file=None, openai_api_key="test", openai_model="test"))
        assignment = SearchAssignment(source="gov24", query="구직", purpose="개인 취업 지원")
        request = ConsultationRequest(question="취업 지원", scope="personal")
        with patch("app.features.consultations.decisions.OpenAI") as client:
            parse = client.return_value.__enter__.return_value.responses.parse
            parse.side_effect = [
                SimpleNamespace(status="completed", output_parsed=SupervisorPlan(assignments=[assignment])),
                SimpleNamespace(status="completed", output_parsed=SearchDecision(query="면접", reasoning="면접 준비 지원 탐색")),
                SimpleNamespace(status="completed", output_parsed=accept()),
            ]
            models.supervise(request, ["gov24"])
            models.plan_search(assignment, None, "면접 지원도 확인해 주세요")
            models.verify(request, [], [], {"gov24": "면접"})
        self.assertEqual(len(parse.call_args_list), 3)
        self.assertIn("슈퍼바이저", parse.call_args_list[0].kwargs["instructions"])
        self.assertIn("검색 에이전트", parse.call_args_list[1].kwargs["instructions"])
        self.assertIn("검증 에이전트", parse.call_args_list[2].kwargs["instructions"])
        self.assertTrue(all(call.kwargs["store"] is False for call in parse.call_args_list))
