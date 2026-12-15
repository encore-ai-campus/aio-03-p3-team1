from unittest import TestCase
from unittest.mock import Mock
from uuid import UUID

from app.core.config import Settings
from app.features.benefits.repository import PostgresBenefitCatalog
from app.features.consultations.schemas import ConfirmedConditions, PersonalConditions
from app.features.benefits.matching import assess_conditions
from app.main import create_app
from test_consultation_chat import TurnRepository
from test_recommend import RecommendDatabase, notice
from tests.test_api import AUTH, OWNER, TestApiClient


class ConsultationRequirementsTests(TestCase):
    def setUp(self):
        rows = [
            notice(1, title="일반 재학생 장학금", summary="등록금 장학금", target="개인", region="전국",
                   criteria=["JA0320", "JA0110=19", "JA0111=34"]),
            notice(2, title="건설노동자 대학생 장학금", summary="건설노동자 본인 및 대학생 자녀 장학금",
                   target="개인", region="전국", criteria=["JA0320", "JA0110=19", "JA0111=34"]),
            notice(3, title="대학생 장학금", summary="장학금 지원", target="개인", region="전국",
                   criteria=["JA0320", "JA0110=19", "JA0111=34"]),
        ]
        self.repo = TurnRepository()
        self.client = TestApiClient(create_app(
            settings=Settings(_env_file=None, openai_api_key=None),
            authenticator=lambda token: OWNER, repository=self.repo,
            benefits=PostgresBenefitCatalog(RecommendDatabase(rows)),
        ))

    def send(self, text, previous=None):
        payload = {"message": text}
        if previous:
            payload["previous_turn_id"] = previous["turn_id"]
        response = self.client.post("/api/v1/consultations/turns", json=payload, headers=AUTH)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_introduction_goal_actual_requirements_and_group_counts(self):
        intro = self.send("난 서울서초구에 살고 대학생이야. 27살이고")
        self.assertEqual(intro["kind"], "clarification")
        self.assertIn("등록금·장학금", [choice["label"] for choice in intro["choices"]])
        self.assertFalse(self.repo.requests)
        school = self.send("등록금과 장학금 지원을 찾아줘", intro)
        self.assertIn("학적", school["message"])
        parent = self.send("재학 중이에요", school)
        self.assertIn("건설근로자", parent["message"])
        result = self.send("해당하지 않아요", parent)
        self.assertEqual(result["kind"], "results")
        self.assertEqual((result["recommended_count"], result["review_count"]), (2, 0))
        self.assertNotIn("건설", " ".join(item["title"] for item in result["result"]["candidates"]))
        context = self.repo.turn_context(UUID(result["turn_id"]), OWNER)
        self.assertEqual(context["conditions"]["personal"]["age_years"], 27)
        self.assertEqual(context["conditions"]["personal"]["residence"], "서울 서초구")
        page = self.client.get(
            f"/api/v1/consultations/turns/{result['turn_id']}/benefits?kind=personal&verdict=match",
            headers=AUTH,
        )
        self.assertEqual(page.status_code, 200, page.text)
        self.assertEqual(page.json()["total"], 2)

    def test_clarification_skips_answer_model_until_results_are_shown(self):
        from app.features.consultations.decisions import VerificationDecision

        answer = Mock(return_value="조건을 확인한 장학금 후보예요.")
        verifier = Mock(return_value=VerificationDecision(
            action="accept", reasoning="장학금 목적에 맞는 공고", research=[], missing_fields=[],
        ))
        runner = self.client.app.state.consultations._runner
        runner._answer_generator, runner._verifier = answer, verifier
        intro = self.send("서울 서초구 27살 대학생이에요.")
        school = self.send("장학금 지원 찾아줘", intro)
        self.assertEqual(school["kind"], "clarification")
        answer.assert_not_called()
        parent = self.send("재학 중이에요", school)
        self.assertEqual(parent["kind"], "clarification")
        answer.assert_not_called()
        result = self.send("해당하지 않아요", parent)
        self.assertEqual(result["kind"], "results")
        answer.assert_called_once()
        self.assertEqual(verifier.call_count, 3)
        response_steps = [step for row in self.repo.requests.values() for step in row["steps"] if step.node == "RESPONSE"]
        self.assertEqual([step.summary["answer_skipped"] for step in response_steps], [True, True, False])

    def test_unknown_requirement_stays_review_and_can_be_skipped(self):
        answer = Mock(return_value="확인이 필요한 후보를 함께 보여드려요.")
        self.client.app.state.consultations._runner._answer_generator = answer
        intro = self.send("서울 서초구 27살 대학생이에요.")
        school = self.send("장학금 지원 찾아줘", intro)
        parent = self.send("잘 모르겠어요", school)
        result = self.send("그냥 보여줘", parent)
        answer.assert_called_once()
        self.assertEqual(result["kind"], "results")
        self.assertEqual((result["recommended_count"], result["review_count"]), (1, 2))
        self.assertEqual(result["result"]["candidates"][0]["verdict"], "match")

    def test_new_goal_during_requirement_uses_new_intent(self):
        intro = self.send("서울 서초구 27살 대학생이에요.")
        school = self.send("장학금 지원 찾아줘", intro)
        result = self.send("장학금 말고 주거 지원 찾아줘", school)
        context = self.repo.turn_context(UUID(result["turn_id"]), OWNER)
        self.assertEqual(context["topic"], "주거")

    def test_precise_income_code_is_checked_without_guessing_from_coarse_band(self):
        criteria = ["JA0202", "JA0110=19", "JA0111=34"]
        unknown = ConfirmedConditions(personal=PersonalConditions(age_years=27, income_band="mid"))
        known = ConfirmedConditions(personal=PersonalConditions(age_years=27, income_code="JA0202"))
        wrong = ConfirmedConditions(personal=PersonalConditions(age_years=27, income_code="JA0205"))
        self.assertEqual(assess_conditions("gov24", criteria, unknown)[0], "needs_review")
        self.assertEqual(assess_conditions("gov24", criteria, known)[0], "match")
        self.assertEqual(assess_conditions("gov24", criteria, wrong)[0], "not_match")
