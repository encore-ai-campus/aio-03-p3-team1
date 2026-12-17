from unittest import TestCase
from unittest.mock import Mock
from uuid import UUID

from app.features.consultations.decisions import ResearchRequest, VerificationDecision
from app.features.consultations.schemas import ConsultationRequest, ConditionCheck
from app.features.consultations.workflow import LangGraphConsultationRunner
from test_consultation_workflow import Catalog
from test_multi_agent_collaboration import supervisor, research, changing_specialist, accept


REQUEST = ConsultationRequest(question="구직 지원 찾아줘", scope="personal", search_topic="구직")


class LatencyTests(TestCase):
    def test_unchanged_strategy_skips_database_and_second_verifier(self):
        catalog, verifier, answer = Catalog(), Mock(return_value=research()), Mock(return_value="후보")
        from app.features.consultations.decisions import SearchDecision
        specialist = Mock(return_value=SearchDecision(query="구직", reasoning="같은 검색 전략"))
        result = LangGraphConsultationRunner(
            catalog, answer, supervisor=supervisor, specialist_planner=specialist, verifier=verifier,
        )(UUID(int=1), REQUEST)
        self.assertEqual((len(catalog.calls), verifier.call_count, specialist.call_count), (1, 1, 2))
        self.assertEqual(result.response.status, "partial")
        review = next(step for step in result.steps if step.node == "VERIFY")
        self.assertEqual(review.error_code, "RESEARCH_NO_PROGRESS")
        self.assertEqual(review.summary["research_skips"], [{"source": "gov24", "reason": "unchanged_query"}])
        self.assertEqual(result.response.search_queries, {"gov24": "구직"})

    def test_nonempty_source_cannot_be_researched_for_being_empty(self):
        catalog = Catalog()
        verifier = Mock(return_value=VerificationDecision(
            action="research", reasoning="결과 없음", missing_fields=[], research=[
                ResearchRequest(source="gov24", feedback="다른 검색어", reason="empty_results"),
            ],
        ))
        result = LangGraphConsultationRunner(catalog, verifier=verifier)(UUID(int=2), REQUEST)
        self.assertEqual(len(catalog.calls), 1)
        self.assertEqual(result.response.status, "partial")
        review = next(step for step in result.steps if step.node == "VERIFY")
        self.assertEqual(review.summary["research_skips"][0]["reason"], "results_not_empty")

    def test_missing_user_fact_becomes_clarification_not_research(self):
        class MissingCatalog(Catalog):
            def search(self, **kwargs):
                page = super().search(**kwargs)
                page.items[0].checks = [ConditionCheck(field="income_code", status="needs_review", reason="소득 확인 필요")]
                return page

        catalog = MissingCatalog()
        verifier = Mock(return_value=VerificationDecision(
            action="research", reasoning="소득 확인", missing_fields=["income_code"], research=[
                ResearchRequest(source="gov24", feedback="소득을 확인", reason="missing_aspect"),
            ],
        ))
        answer = Mock(return_value="답변")
        result = LangGraphConsultationRunner(catalog, answer, verifier=verifier)(
            UUID(int=3), REQUEST, answer_needed=lambda candidates: False,
        )
        self.assertEqual(len(catalog.calls), 1)
        answer.assert_not_called()
        self.assertIn("income_code", result.response.missing_fields)
        self.assertEqual(next(step for step in result.steps if step.node == "VERIFY").summary["review_action"], "clarify")

    def test_empty_source_can_research_and_verify_changed_strategy(self):
        class EmptyCatalog(Catalog):
            def search(self, **kwargs):
                page = super().search(**kwargs)
                if len(self.calls) == 1:
                    page.items = []
                    page.sources[0] = page.sources[0].model_copy(update={"search_status": "empty", "candidate_count": 0})
                return page

        catalog = EmptyCatalog()
        decision = VerificationDecision(action="research", reasoning="검색 0건", missing_fields=[], research=[
            ResearchRequest(source="gov24", feedback="직업훈련으로 검색", reason="empty_results"),
        ])
        verifier = Mock(side_effect=[decision, accept()])
        result = LangGraphConsultationRunner(catalog, supervisor=supervisor,
            specialist_planner=changing_specialist, verifier=verifier)(UUID(int=4), REQUEST)
        self.assertEqual((len(catalog.calls), verifier.call_count), (2, 2))
        self.assertEqual(result.response.status, "completed")
        self.assertEqual(result.response.search_queries, {"gov24": "직업훈련"})

    def test_direct_consultation_still_generates_answer(self):
        answer = Mock(return_value="최종 답변")
        result = LangGraphConsultationRunner(Catalog(), answer, verifier=lambda *args: accept())(UUID(int=5), REQUEST)
        answer.assert_called_once()
        self.assertEqual(result.response.answer, "최종 답변")
