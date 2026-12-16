from datetime import date
from types import SimpleNamespace
from unittest import TestCase

from app.core.config import Settings
from app.main import create_app
from app.features.benefits.schemas import BenefitItem, BenefitPage
from tests.test_benefits import NOTICE, PUBLISHED_AT
from tests.test_api import AUTH, OTHER, OWNER, MemoryRepository, TestApiClient
from tests.test_consultation_workflow import Catalog


class TurnRepository(MemoryRepository):
    def __init__(self):
        super().__init__()
        self.turns = {}

    def save_turn(self, turn_id, user_id, context):
        self.turns[user_id, turn_id] = context

    def turn_context(self, turn_id, user_id):
        return self.turns.get((user_id, turn_id))


class ChatCatalog(Catalog):
    total_matches = 2

    def search(self, **kwargs):
        page = super().search(**kwargs)
        if page.items:
            page.items[0].application_deadline = date(2026, 12, 23)
            page.items.append(SimpleNamespace(**{
                **vars(page.items[0]), "title": "구직 훈련비", "external_id": "2", "benefit_id": "gov24.Mg",
                "application_deadline": None, "apply_method": "온라인 접수",
            }))
            for number in range(3, min(self.total_matches, kwargs["page_size"]) + 1):
                page.items.append(SimpleNamespace(**{
                    **vars(page.items[0]), "title": f"구직 지원 {number}", "external_id": str(number),
                    "benefit_id": f"test-benefit-{number}",
                }))
            page.sources[0].candidate_count = self.total_matches
        return page


# A saved profile with every core condition, so tests about other behavior are not interrupted
# by follow-up questions. Tests about questions pass their own profile.
PROFILE = {
    "personal": {"residence": "관악구", "age_years": 29, "employment_status": "seeking"},
    "business": {"location": "서울 중구", "industry": "food"},
}
WITHOUT_RESIDENCE = {"personal": {"age_years": 29, "employment_status": "seeking"}}


class ChatTestCase(TestCase):
    def setUp(self):
        self.catalog = ChatCatalog()
        self.repo = TurnRepository()
        self.client = TestApiClient(create_app(
            settings=Settings(_env_file=None, openai_api_key=None),
            authenticator=lambda token: OWNER if token == "owner" else OTHER,
            repository=self.repo, benefits=self.catalog,
        ))

    def send(self, message, previous=None, profile=PROFILE, **fields):
        if previous is None and profile is not None:
            fields.setdefault("confirmed_conditions", profile)
        payload = {"message": message, **fields}
        if previous:
            payload["previous_turn_id"] = previous["turn_id"]
        response = self.client.post("/api/v1/consultations/turns", json=payload, headers=AUTH)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()


class ChatApiTests(ChatTestCase):
    def test_missing_region_is_asked_and_search_waits_for_answer(self):
        for question in ("장학금 지원 찾아줘", "우리 동네 구직 지원 찾아줘"):
            with self.subTest(question=question):
                self.catalog.calls.clear()
                prompt = self.send(question, profile=WITHOUT_RESIDENCE)
                self.assertEqual(prompt["kind"], "clarification")
                self.assertIn("어느 지역", prompt["message"])
                self.assertEqual(self.catalog.calls, [])
                invalid = self.send("음 잘 생각이 안 나요", prompt)
                self.assertEqual(invalid["kind"], "clarification")
                self.assertEqual(self.catalog.calls, [])
                result = self.send("서울 서초구요", invalid)
                self.assertEqual(result["kind"], "results")
                self.assertEqual(self.catalog.calls[0][2].personal.residence, "서울 서초구")

    def test_ambiguous_region_requires_province_and_preserves_district(self):
        for district, province in (("중구", "서울"), ("중구", "부산"), ("강서구", "서울"), ("고성군", "강원")):
            with self.subTest(district=district, province=province):
                self.catalog.calls.clear()
                prompt = self.send(f"{district}에 사는 29세 구직자예요. 구직 지원 찾아줘", profile=WITHOUT_RESIDENCE)
                self.assertEqual(prompt["kind"], "clarification")
                self.assertIn("시·도", prompt["message"])
                self.assertEqual(self.catalog.calls, [])
                result = self.send(province + "이요", prompt)
                self.assertEqual(result["kind"], "results")
                self.assertEqual(self.catalog.calls[0][2].personal.residence, province + " " + district)

    def test_unambiguous_or_saved_region_is_not_asked_again(self):
        for question, profile, expected in (
            ("서울 중구 사는 29세 구직자예요. 구직 지원 찾아줘", WITHOUT_RESIDENCE, "서울 중구"),
            ("구직 지원 찾아줘", PROFILE, "관악구"),
        ):
            with self.subTest(question=question):
                self.catalog.calls.clear()
                result = self.send(question, profile=profile)
                self.assertEqual(result["kind"], "results")
                self.assertEqual(self.catalog.calls[0][2].personal.residence, expected)

    def test_business_region_is_separate_from_residence(self):
        profile = {"personal": {"residence": "서울 서초구"}, "business": {"industry": "food"}}
        prompt = self.send("우리 지역 창업 지원 찾아줘", profile=profile)
        self.assertIn("사업장", prompt["message"])
        ambiguous = self.send("중구요", prompt)
        self.assertIn("시·도", ambiguous["message"])
        self.assertEqual(self.catalog.calls, [])
        self.send("대전이요", ambiguous)
        self.assertEqual(self.catalog.calls[0][2].business.location, "대전 중구")

    def test_profile_search_uses_job_topic_when_extractor_returns_no_topic(self):
        from app.features.consultations.schemas import ConditionDraft, ConfirmedConditions
        self.client.app.state.consultation_chat.extract = lambda question, saved: ConditionDraft(
            scope="personal", suggested_conditions=ConfirmedConditions.model_validate(PROFILE),
            search_topic=None, missing_fields=[], message="",
        )
        result = self.send("29살 관악구 구직자예요. 받을 수 있는 혜택이 있나요?")
        self.assertEqual(result["search_topic"], "구직")
        self.assertEqual(self.catalog.calls[0][1], "구직")

    def test_all_results_reuses_turn_conditions_and_paginates(self):
        self.catalog.total_matches = 24
        turn = self.send("29살 관악구 구직자예요. 구직 지원 찾아줘")
        self.assertEqual(turn["total_count"], 24)
        self.assertEqual(len(turn["result"]["candidates"]), 6)
        self.assertEqual(turn["review_count"], 24)
        self.assertIn("6건을 먼저", turn["message"])
        calls = []

        def search(**kwargs):
            calls.append(kwargs)
            offset = (kwargs["page"] - 1) * kwargs["page_size"]
            return BenefitPage(items=[
                BenefitItem(**{**NOTICE, "external_id": str(index)}, benefit_id=f"gov24.{index}",
                            kind="personal", collected_at=PUBLISHED_AT,
                            freshness="latest_verified", verdict="needs_review", checks=[])
                for index in range(offset, min(offset + kwargs["page_size"], 24))
            ], sources=[], total=24, page=kwargs["page"], page_size=kwargs["page_size"])

        self.client.app.state.benefits = SimpleNamespace(search=search)
        url = f"/api/v1/consultations/turns/{turn['turn_id']}/benefits?kind=personal"
        first = self.client.get(url, headers=AUTH)
        second = self.client.get(url + "&page=2", headers=AUTH)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual([len(first.json()["items"]), len(second.json()["items"])], [20, 4])
        self.assertEqual(calls[0]["conditions"].personal.residence, "관악구")
        self.assertEqual(calls[0]["conditions"].personal.age_years, 29)
        self.assertEqual(calls[0]["query"], turn["search_topic"])
        self.assertTrue(calls[0]["restrict_region"])
        self.assertEqual(self.client.get(url).status_code, 401)
        self.assertEqual(self.client.get(url, headers={"Authorization": "Bearer other"}).status_code, 404)
        wrong_scope = self.client.get(url.replace("personal", "business"), headers=AUTH)
        self.assertEqual(wrong_scope.status_code, 422)

    def test_local_search_and_grounded_follow_ups(self):
        need_region = self.send("우리 동네 구직 지원 찾아줘", profile=WITHOUT_RESIDENCE)
        self.assertEqual(need_region["kind"], "clarification")
        self.assertFalse(self.catalog.calls)
        results = self.send("관악구요", need_region)
        self.assertEqual(results["condition_updates"]["personal"]["residence"], "관악구")
        self.assertEqual(results["kind"], "results")
        source, topic, conditions = self.catalog.calls[0]
        self.assertEqual((source, topic, conditions.personal.residence), ("gov24", "구직", "관악구"))
        self.assertEqual(len(results["result"]["candidates"]), 2)
        deadline = self.send("첫 번째 건 언제까지야?", results)
        self.assertIsNone(deadline["condition_updates"])
        self.assertIn("2026-12-23", deadline["message"])
        second = self.send("두 번째는?", deadline)
        self.assertIn("구직 훈련비", second["message"])
        self.assertIn("마감일이 없어요", second["message"])
        self.assertIn("온라인 접수", self.send("어떻게 신청해?", second)["message"])
        self.assertEqual(len(self.catalog.calls), 1)

    def test_remembers_count_before_limit_even_after_another_follow_up(self):
        self.catalog.total_matches = 24
        results = self.send("구직 지원 찾아줘")
        self.assertEqual(len(results["result"]["candidates"]), 6)
        first = self.send("첫 번째 건 언제까지야?", results)
        for question in ("6개밖에 없는거야?", "추천 혜택이 총 몇 건이야?", "이게 다야?", "더 없어?"):
            with self.subTest(question=question):
                answer = self.send(question, first)
                self.assertEqual(answer["kind"], "follow_up")
                self.assertIn("총 24건", answer["message"])
                self.assertIn("6건을 먼저", answer["message"])
        self.assertEqual(len(self.catalog.calls), 1)

    def test_count_distinguishes_complete_partial_and_unavailable(self):
        self.catalog.total_matches = 6
        results = self.send("구직 지원 찾아줘")
        answer = self.send("6개뿐이야?", results)["message"]
        self.assertIn("총 6건", answer)
        self.assertIn("모두 보여", answer)
        mixed = self.send("개인 혜택과 사업자 지원 둘 다 찾아줘")
        self.assertIn("일부 출처", self.send("이게 다야?", mixed)["message"])
        failed = self.send("사업자 지원 찾아줘")
        self.assertIn("확인하지 못했어요", self.send("몇 건이야?", failed)["message"])

    def test_unambiguous_search_and_ambiguous_reference(self):
        results = self.send("29세 관악구 구직 지원 찾아줘")
        pending = self.send("마감일 알려줘", results)
        self.assertEqual(pending["kind"], "clarification")
        invalid = self.send("8번", pending)
        self.assertEqual(invalid["kind"], "clarification")
        first = self.send("1", invalid)
        self.assertIn("2026-12-23", first["message"])
        title = self.send("구직 훈련비 신청 방법은?", first)
        self.assertIn("온라인 접수", title["message"])
        independent = self.send("창업 지원 찾아줘", results)
        self.assertEqual(independent["kind"], "results")
        self.assertEqual([call[0] for call in self.catalog.calls], ["gov24", "bizinfo"])

    def test_scope_region_skip_and_owner_isolation(self):
        business = self.send(
            "우리 지역 키오스크 지원 찾아줘", profile={**PROFILE, "business": {"industry": "food"}},
        )
        self.assertIn("사업장", business["message"])
        district = self.send("중구요", business)
        self.assertIn("시·도", district["message"])
        self.send("서울이요", district)
        self.assertEqual(self.catalog.calls[0][2].business.location, "서울 중구")
        self.send("잘 모르겠어요", business)
        self.assertIsNone(self.catalog.calls[-1][2].business.location)
        url = "/api/v1/consultations/turns"
        payload = {"message": "서울", "previous_turn_id": business["turn_id"]}
        self.assertEqual(self.client.post(url, json=payload).status_code, 401)
        other = self.client.post(url, json=payload, headers={"Authorization": "Bearer other"})
        self.assertEqual(other.status_code, 404)

    def test_profile_supplies_region_without_blocking_on_optional_conditions(self):
        result = self.send("우리 동네 구직 지원 찾아줘", profile={"personal": PROFILE["personal"]})
        self.assertIsNone(result["condition_updates"])
        self.assertEqual(result["kind"], "results")
        self.assertEqual(self.catalog.calls[0][2].personal.residence, "관악구")

    def test_topic_reply_all_candidates_and_topic_change(self):
        greeting = self.send("안녕하세요")
        self.assertEqual(greeting["kind"], "clarification")
        results = self.send("구직이요", greeting)
        self.assertEqual(self.catalog.calls[0][1], "구직")
        income = self.send("그중 소득을 보는 것도 있어?", results)
        self.assertEqual(income["kind"], "follow_up")
        self.assertIn("구직 훈련비", income["message"])
        self.assertIn("확인하기 어려워요", income["message"])
        new_topic = self.send("주거 지원도 받을 수 있어?", income)
        self.assertEqual(new_topic["kind"], "results")
        self.assertEqual(self.catalog.calls[-1][1], "주거")

    def test_explicit_mixed_request_and_empty_result_followup(self):
        self.send("개인 혜택과 사업자 지원 둘 다 찾아줘")
        self.assertEqual([call[0] for call in self.catalog.calls], ["gov24", "bizinfo"])
        no_items = self.send("개인사업자 키오스크 지원 찾아줘")
        response = self.send("첫 번째는?", no_items)
        self.assertIn("공고가 없어요", response["message"])
        self.assertEqual(len(self.catalog.calls), 3)


class FollowUpQuestionTests(ChatTestCase):
    def labels(self, turn):
        return [choice["label"] for choice in turn["choices"]]

    def test_asks_missing_core_conditions_one_at_a_time_up_to_two(self):
        region = self.send("구직 지원 찾아줘", profile={})
        self.assertEqual(region["kind"], "clarification")
        self.assertIn("서울", self.labels(region))
        self.assertEqual(self.labels(region)[-1], "그냥 보여줘")
        age = self.send("관악구요", region)
        self.assertEqual(age["kind"], "clarification")
        self.assertIn("나이", age["message"])
        self.assertFalse(self.catalog.calls)
        results = self.send("33살이요", age)
        self.assertEqual(results["kind"], "results")
        self.assertEqual(results["choices"], [])
        conditions = self.catalog.calls[0][2].personal
        self.assertEqual((conditions.residence, conditions.age_years, conditions.employment_status), ("관악구", 33, None))
        self.assertEqual(results["condition_updates"]["personal"]["age_years"], 33)

    def test_saved_profile_fills_conditions_before_asking(self):
        status = self.send("구직 지원 찾아줘", profile={"personal": {"residence": "관악구", "age_years": 29}})
        self.assertIn("상황", status["message"])
        self.assertEqual(self.labels(status), ["구직 중", "재직 중", "학생", "그냥 보여줘"])
        results = self.send(status["choices"][1]["message"], status)
        self.assertEqual(results["kind"], "results")
        self.assertEqual(self.catalog.calls[0][2].personal.employment_status, "working")

    def test_show_now_skips_the_remaining_questions(self):
        region = self.send("구직 지원 찾아줘", profile={})
        results = self.send("그냥 보여줘", region)
        self.assertEqual(results["kind"], "results")
        self.assertIsNone(self.catalog.calls[0][2].personal.residence)

    def test_anything_skips_region_and_core_questions(self):
        for message in ("아무거나 보여줘", "모두 추천해줘", "일단 찾아주세요"):
            for profile in ({}, {"personal": {"residence": "관악구"}}):
                with self.subTest(message=message, profile=profile):
                    prompt = self.send("구직 지원 찾아줘", profile=profile)
                    self.assertEqual(prompt["kind"], "clarification")
                    result = self.send(message, prompt)
                    self.assertEqual(result["kind"], "results")
                    self.assertEqual(self.catalog.calls[-1][1], "구직")

    def test_anything_skips_notice_requirement_without_inventing_income(self):
        from uuid import uuid4
        from app.features.consultations.chat import TurnContext
        for message in ("아무거나 보여줘", "모두 추천해줘", "일단 찾아주세요"):
            with self.subTest(message=message):
                turn_id = uuid4()
                context = TurnContext(conditions=PROFILE, topic="장학", pending_requirement="income_code")
                self.repo.save_turn(turn_id, OWNER, context.model_dump(mode="json"))
                result = self.send(message, {"turn_id": str(turn_id)})
                self.assertEqual(result["kind"], "results")
                self.assertIsNone(self.catalog.calls[-1][2].personal.income_code)

    def test_unknown_answer_counts_as_asked(self):
        age = self.send("구직 지원 찾아줘", profile={"personal": {"residence": "관악구"}})
        status = self.send("잘 모르겠어", age)
        self.assertIn("상황", status["message"])
        results = self.send("음 기타", status)
        self.assertEqual(results["kind"], "results")
        self.assertIsNone(self.catalog.calls[0][2].personal.age_years)

    def test_business_asks_industry(self):
        industry = self.send("창업 지원 찾아줘", profile={"business": {"location": "서울 중구"}})
        self.assertIn("업종", industry["message"])
        self.send("음식점업이에요", industry)
        self.assertEqual(self.catalog.calls[0][2].business.industry, "food")

    def test_a_new_request_while_asking_starts_over(self):
        age = self.send("구직 지원 찾아줘", profile={"personal": {"residence": "관악구", "employment_status": "seeking"}})
        self.assertIn("나이", age["message"])
        again = self.send("주거 지원 찾아줘", age)
        self.assertIn("나이", again["message"])
        results = self.send("그냥 보여줘", again)
        self.assertEqual(results["kind"], "results")
        self.assertEqual(self.catalog.calls[0][1], "주거")
