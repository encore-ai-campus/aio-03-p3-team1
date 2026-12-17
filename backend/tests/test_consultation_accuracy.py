"""실제 공고로 시험하다 찾은 잘못된 추천과 답변이 다시 생기지 않는지 확인한다."""

from types import SimpleNamespace
from unittest import TestCase

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.features.benefits.matching import eligibility_gap_checks
from app.features.benefits.recommend import Recommendation, merge_recommendation_checks
from app.features.benefits.routes import router as benefits_router
from app.features.benefits.schemas import BenefitPage
from app.features.benefits.typo import alternative_queries
from app.features.consultations.agents import document_names
from app.features.consultations.chat import TurnContext, note_other_facts
from app.features.consultations.dialogue import ANYTHING
from app.features.consultations.follow_up import answer_reference, detail_requested
from app.features.consultations.locations import fallback_mentions
from app.features.consultations.schemas import Candidate, ConfirmedConditions, PersonalConditions


def living_in(place):
    return ConfirmedConditions(personal=PersonalConditions(residence=place))


def fields(row, conditions):
    return [check.field for check in eligibility_gap_checks({"source": "gov24", **row}, conditions)]


class RecommendationGapTest(TestCase):
    def test_local_notice_needs_a_known_matching_region(self):
        row = {"title": "장학생 선발", "region": "전북특별자치도 정읍시"}
        self.assertEqual(fields(row, None), ["residence"])
        self.assertEqual(fields(row, living_in("unknown")), ["residence"])
        self.assertEqual(fields(row, living_in("서울 강남구")), ["residence"])
        self.assertEqual(fields(row, living_in("전북 정읍시")), [])

    def test_nationwide_notice_needs_no_region(self):
        self.assertEqual(fields({"title": "구직급여", "region": "전국"}, None), [])

    def test_missing_region_is_not_read_as_nationwide(self):
        self.assertEqual(fields({"title": "남도장학회 장학금", "region": None}, living_in("서울")), ["residence"])

    def test_region_question_survives_recommendation_merge(self):
        row = {"source": "gov24", "title": "장학생 선발", "region": "전북특별자치도 정읍시"}
        checks = merge_recommendation_checks(Recommendation(source="gov24"), row, eligibility_gap_checks(row, None))
        self.assertIn(("residence", "needs_review"), [(check.field, check.status) for check in checks])

    def test_notice_for_a_special_group_is_never_a_plain_match(self):
        for title in ("장애인 취업성공패키지", "산재근로자 직업훈련", "국가유공자 취업지원", "북한이탈주민 의료지원"):
            self.assertEqual(fields({"title": title, "region": "전국"}, living_in("서울")), ["special_group"], title)
        for title in ("구직자 취업지원 서비스 제공", "비장애 형제자매 상담", "통신장애 보상"):
            self.assertEqual(fields({"title": title, "region": "전국"}, living_in("서울")), [], title)


class ResidenceTest(TestCase):
    def test_place_before_age_or_status_is_residence(self):
        for message, place in (
            ("서울 강남구 25살 학생 장학금 찾아줘", "서울 강남구"),
            ("부산 해운대구 40살 직장인 주거 지원 찾아줘", "부산 해운대구"),
            ("강남구 25살 장학금", "강남구"),
            ("25살 서울 강남구 학생이에요", "서울 강남구"),
        ):
            self.assertEqual(fallback_mentions(message).residence, place, message)

    def test_other_places_are_not_guessed(self):
        for message in ("서울 강남구에 있는 회사에 다니는 25살이에요", "부산대학교 학생이에요", "서울 전시회 참가 지원 찾아줘",
                        "서울 강남구 25살인데 부산 사하구 30살 언니 것도 찾아줘"):
            self.assertIsNone(fallback_mentions(message).residence, message)


class DocumentAnswerTest(TestCase):
    def answer(self, text, documents):
        item = Candidate(source="gov24", external_id="1", title="월세 지원", source_url="https://example.com/1",
                         verdict="match", checks=[], application_period="상시신청", summary="월 20만원", documents=documents)
        return answer_reference("".join(text.split()), [item], None, None, "deadline")[0]

    def test_documents_question_lists_documents(self):
        answer = self.answer("첫번째 서류 뭐 필요해?", ["임대차계약서", "가족관계증명서(해당되면)"])
        self.assertIn("임대차계약서, 가족관계증명서(해당되면)", answer)
        self.assertNotIn("상시신청", answer)
        self.assertIn("[공고 원문 보기](https://example.com/1)", answer)

    def test_missing_documents_are_not_invented(self):
        self.assertIn("서류 정보가 없어요", self.answer("첫번째 서류 뭐 필요해?", None))

    def test_amount_question_does_not_repeat_the_previous_detail(self):
        self.assertIn("월 20만원", self.answer("첫번째 얼마 줘?", None))

    def test_deadline_for_documents_is_still_a_deadline(self):
        self.assertEqual(detail_requested("서류언제까지내야해"), "deadline")

    def test_notes_are_not_documents(self):
        paper = SimpleNamespace(title="신청서", kind="submit", optional=False)
        self.assertEqual(document_names([paper, SimpleNamespace(title="유의사항", kind="note", optional=False)]), ["신청서"])
        self.assertIsNone(document_names(None))


class TypoTest(TestCase):
    def test_spacing_and_single_letter_typos(self):
        for query, fixed in (("월새", "월세"), ("장 학 금", "장학금"), ("키오스끄", "키오스크"), ("청년 월새", "청년 월세")):
            self.assertIn(fixed, alternative_queries(query), query)

    def test_unknown_or_correct_words_are_left_alone(self):
        for query in ("월세", "ㄱㄴㄷ", "%", "진주시", "abc"):
            self.assertEqual(alternative_queries(query), [], query)

    def test_search_is_retried_only_when_nothing_is_found(self):
        asked = []

        def search(**options):
            asked.append(options["query"])
            return BenefitPage(items=[], sources=[], total=3 if options["query"] == "월세" else 0, page=1, page_size=20)

        app = FastAPI()
        app.state.benefits = SimpleNamespace(search=search)
        app.include_router(benefits_router)
        client = TestClient(app)
        corrected = client.get("/api/v1/benefits", params={"q": "월새"}).json()
        self.assertEqual((corrected["total"], corrected["corrected_query"]), (3, "월세"))
        self.assertIsNone(client.get("/api/v1/benefits", params={"q": "월세"}).json()["corrected_query"])
        self.assertEqual(asked, ["월새", "월세", "월세"])


class OffTopicReplyTest(TestCase):
    def test_short_facts_are_kept(self):
        context = TurnContext()
        self.assertTrue(note_other_facts(context, "27살이요", skip="income_code"))
        self.assertEqual((context.conditions.personal.age_years, context.noted), (27, ["만 27세"]))
        self.assertTrue(note_other_facts(context, "구직 중이에요"))
        self.assertEqual(context.conditions.personal.employment_status, "seeking")
        self.assertTrue(note_other_facts(context, "1인 가구예요"))
        self.assertEqual(context.noted[-1], "1인 가구")

    def test_bare_numbers_and_chatter_are_not_facts(self):
        context = TurnContext()
        for message in ("27", "글쎄요", "월세 지원 찾아줘"):
            self.assertFalse(note_other_facts(context, message), message)
        self.assertIsNone(context.conditions.personal)

    def test_show_anything_phrases(self):
        for text in ("그냥보여줘", "아무거나보여줘", "다보여주세요", "알아서추천해줘"):
            self.assertIsNotNone(ANYTHING.fullmatch(text), text)
        for text in ("월세보여줘", "그냥궁금해서요", "다른공고보여줘"):
            self.assertIsNone(ANYTHING.fullmatch(text), text)
