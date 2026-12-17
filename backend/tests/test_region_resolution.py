from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from uuid import UUID

from app.core.config import Settings
from app.core.region_catalog import region_catalog
from app.features.consultations.intake import openai_condition_draft
from app.features.consultations.locations import extract_region_reply
from app.features.consultations.schemas import ConfirmedConditions, PersonalConditions, RegionMentions
from test_consultation_chat import ChatTestCase, WITHOUT_RESIDENCE
from tests.test_api import OWNER


class RegionResolutionTests(ChatTestCase):
    def test_songdo_candidates_and_city_confirmation(self):
        prompt = self.send("송도 살아. 구직 지원 찾아줘", profile=WITHOUT_RESIDENCE)
        self.assertEqual(prompt["kind"], "clarification")
        labels = [choice["label"] for choice in prompt["choices"]]
        self.assertTrue(any("인천" in label and "송도동" in label for label in labels))
        self.assertTrue(any("부산" in label and "암남동" in label for label in labels))
        self.assertFalse(self.catalog.calls)
        for city, expected in (("인천", "인천 연수구 송도동"), ("부산", "부산 서구 암남동")):
            with self.subTest(city=city):
                self.catalog.calls.clear()
                result = self.send(city + "이요", prompt)
                self.assertEqual(result["kind"], "results")
                self.assertEqual(self.catalog.calls[0][2].personal.residence, expected)

    def test_ambiguous_introduction_survives_goal_selection(self):
        intro = self.send("송도 살아", profile=WITHOUT_RESIDENCE)
        self.assertIn("어떤 도움", intro["message"])
        prompt = self.send("취업 준비 지원을 찾아줘", intro)
        self.assertIn("송도", prompt["message"])
        self.assertTrue(any("부산" in choice["label"] for choice in prompt["choices"]))
        self.assertFalse(self.catalog.calls)

    def test_business_location_is_separate(self):
        profile = {"personal": {"residence": "서울 서초구"}, "business": {"industry": "food"}}
        prompt = self.send("송도에서 가게 운영해요. 창업 지원 찾아줘", profile=profile)
        self.assertEqual(prompt["kind"], "clarification")
        result = self.send("부산이요", prompt)
        self.assertEqual(result["kind"], "results")
        self.assertEqual(self.catalog.calls[0][2].business.location, "부산 서구 암남동")
        saved = self.repo.turn_context(UUID(result["turn_id"]), OWNER)
        self.assertEqual(saved["conditions"]["personal"]["residence"], "서울 서초구")

    def test_unknown_or_invented_region_does_not_start_search(self):
        chat = self.client.app.state.consultation_chat
        prompt = self.send("구직 지원 찾아줘", profile=WITHOUT_RESIDENCE)
        chat.extract_region = lambda message, pending: RegionMentions(residence="인천 송도")
        result = self.send("송도요", prompt)
        self.assertEqual(result["kind"], "clarification")
        self.assertFalse(self.catalog.calls)
        chat.extract_region = lambda message, pending: RegionMentions(residence="가상동네")
        unknown = self.send("가상동네요", prompt)
        self.assertIn("확인하지 못했어요", unknown["message"])
        self.assertFalse(self.catalog.calls)


class RegionModelTests(TestCase):
    def test_model_extracts_home_separately_from_school(self):
        settings = Settings(_env_file=None, openai_api_key="test", openai_model="test")
        with patch("app.features.consultations.intake.OpenAI") as client:
            parse = client.return_value.__enter__.return_value.responses.parse
            parse.return_value = SimpleNamespace(status="completed", output_parsed=SimpleNamespace(
                scope="personal", search_topic="주거",
                conditions=ConfirmedConditions(personal=PersonalConditions(residence="송도")),
                locations=RegionMentions(residence="송도"),
            ))
            draft = openai_condition_draft(settings, "학교는 서울인데 집은 송도야. 주거 지원 찾아줘", None)
        self.assertEqual(draft.location_mentions.residence, "송도")
        self.assertIn("학교·직장·방문지는 제외", parse.call_args.kwargs["instructions"])

    def test_reply_model_returns_only_mentioned_city(self):
        settings = Settings(_env_file=None, openai_api_key="test", openai_model="test")
        with patch("app.features.consultations.locations.OpenAI") as client:
            parse = client.return_value.__enter__.return_value.responses.parse
            parse.return_value = SimpleNamespace(status="completed", output_parsed=RegionMentions(residence="부산"))
            result = extract_region_reply(settings, "부산이요", "residence")
        self.assertEqual(result.residence, "부산")
        self.assertFalse(parse.call_args.kwargs["store"])

    def test_other_shared_places_use_the_same_dataset(self):
        catalog = region_catalog()
        self.assertGreater(len(catalog.candidates("중구")), 1)
        self.assertGreater(len(catalog.candidates("중앙동")), 1)
        self.assertEqual(catalog.candidates("부산 송도"), ["부산광역시 서구 암남동"])
