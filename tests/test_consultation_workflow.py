from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from uuid import UUID, uuid4

from app.core.config import Settings
from app.core.database import DatabaseUnavailable
from app.features.consultations.answer import SearchTerm, openai_search_planner
from app.features.consultations.conditions import prepare_conditions, search_topic
from app.features.consultations.repository import trace_summary
from app.features.consultations.schemas import (
    BusinessConditions, ConfirmedConditions, ConsultationRequest, PersonalConditions, SourceResult,
)
from app.features.consultations.workflow import LangGraphConsultationRunner
from tests.trace_consultation import main as trace_main


class Catalog:
    def __init__(self):
        self.calls = []
        self.version = uuid4()

    def search(self, *, source, query, sort, page_size, conditions, restrict_region=False):
        if not restrict_region:
            raise AssertionError("Consultations must request region filtering")
        self.calls.append((source, query, conditions))
        available = source == "gov24"
        return SimpleNamespace(
            items=[SimpleNamespace(
                benefit_id="gov24.MQ", source="gov24", external_id="1", title="구직 지원",
                source_url="https://www.gov.kr/notice/1", application_deadline=None,
                verdict="needs_review", checks=[],
            )] if available else [],
            sources=[SourceResult(
                source=source, search_status="ok" if available else "unavailable",
                candidate_count=1 if available else 0,
                dataset_version_id=self.version if available else None,
                freshness="latest_verified" if available else "unavailable",
            )],
            latest_source_runs={source: self.version} if available else {},
        )


class ConsultationWorkflowTests(TestCase):
    def test_detects_personal_conditions_as_draft(self):
        result = prepare_conditions("29살 서울 관악구 구직자예요.")

        self.assertEqual(result.scope, "personal")
        self.assertEqual(result.suggested_conditions.personal.age_years, 29)
        self.assertEqual(result.suggested_conditions.personal.residence, "서울 관악구")
        self.assertIn("personal.income_band", result.missing_fields)

    def test_draft_does_not_convert_thresholds_into_exact_values(self):
        result = prepare_conditions("29세 미만이고 가게 직원 5명 미만입니다.")

        self.assertEqual(result.scope, "both")
        self.assertIn("personal.age_years", result.missing_fields)
        self.assertIn("business.employee_count", result.missing_fields)

    def test_draft_detects_explicit_activity_status(self):
        saved = ConfirmedConditions(personal=PersonalConditions(employment_status="seeking"))
        for question, expected in (
            ("난 서울살고 21살 대학생이야 내가 받을 혜택뭐있어", "student"),
            ("지금 학교에 재학 중이에요.", "student"),
            ("요즘 취업 준비 중이에요. 지원이 있나요?", "seeking"),
            ("저는 회사에 다니고 있어요. 받을 혜택이 있나요?", "working"),
            ("현재 재직 중입니다.", "working"),
            ("지금 대학생이고 구직 중이에요.", "unknown"),
        ):
            with self.subTest(question=question):
                draft = prepare_conditions(question, saved)
                self.assertEqual(draft.suggested_conditions.personal.employment_status, expected)

    def test_draft_does_not_treat_a_search_topic_as_the_users_status(self):
        saved = ConfirmedConditions(personal=PersonalConditions(employment_status="working"))
        for question in ("대학생 혜택 알려줘.", "대학생이 아니에요. 혜택 알려줘."):
            with self.subTest(question=question):
                draft = prepare_conditions(question, saved)
                self.assertEqual(draft.suggested_conditions.personal.employment_status, "working")

    def test_draft_keeps_independently_stated_residence_and_business_location(self):
        response = prepare_conditions("서울특별시 관악구에 거주하고 마포구에서 가게를 운영합니다.")

        self.assertEqual(response.suggested_conditions.personal.residence, "서울특별시 관악구")
        self.assertEqual(response.suggested_conditions.business.location, "마포구")

    def test_search_topic_can_find_terms_outside_common_examples(self):
        self.assertEqual(search_topic("경기도에 살고 있는데 농기계 임대 지원이 있나요?"), "농기계")
        self.assertIsNone(search_topic("혜택이나 지원이 있나요?"))

    def test_intake_extracts_the_seocho_profile_and_topic_in_one_call(self):
        from app.features.consultations.intake import openai_condition_draft

        settings = Settings(_env_file=None, openai_api_key="test-key", openai_model="test-model")
        question = "서울 서초구살고 27살이야"
        saved = ConfirmedConditions(personal=PersonalConditions(income_band="low", age_years=30))
        proposed = ConfirmedConditions(personal=PersonalConditions(residence="서울 서초구", age_years=27))
        with patch("app.features.consultations.intake.OpenAI") as client:
            endpoint = client.return_value.__enter__.return_value.responses.parse
            endpoint.return_value = SimpleNamespace(
                status="completed", output_parsed=SimpleNamespace(conditions=proposed, search_topic=None, scope="personal"),
            )
            draft = openai_condition_draft(settings, question, saved)

        endpoint.assert_called_once()
        self.assertFalse(endpoint.call_args.kwargs["store"])
        self.assertNotIn("income_band", endpoint.call_args.kwargs["input"])
        self.assertEqual(draft.suggested_conditions.personal.residence, "서울 서초구")
        self.assertEqual(draft.suggested_conditions.personal.age_years, 27)
        self.assertEqual(draft.suggested_conditions.personal.income_band, "low")
        self.assertIsNone(draft.search_topic)

    def test_intake_falls_back_to_rules_for_an_incomplete_response(self):
        from app.features.consultations.intake import openai_condition_draft

        settings = Settings(_env_file=None, openai_api_key="test-key", openai_model="test-model")
        with patch("app.features.consultations.intake.OpenAI") as client:
            endpoint = client.return_value.__enter__.return_value.responses.parse
            endpoint.return_value = SimpleNamespace(status="incomplete", output_parsed=None)
            draft = openai_condition_draft(settings, "서울 서초구살고 27살이야. 구직 지원이 궁금해.", None)
        endpoint.assert_called_once()
        self.assertEqual(draft.search_topic, "구직")
        self.assertEqual(draft.suggested_conditions.personal.residence, "서울 서초구")

    def test_saved_business_conditions_do_not_change_a_personal_consultation(self):
        from app.features.consultations.intake import openai_condition_draft

        question = "29살 관악구 구직자예요. 받을 수 있는 혜택이 있나요?"
        saved = ConfirmedConditions(business=BusinessConditions(location="서울", industry="food", operating_years=3))
        rule_draft = prepare_conditions(question, saved)
        self.assertEqual(rule_draft.scope, "personal")
        self.assertEqual(rule_draft.suggested_conditions.personal.residence, "관악구")

        settings = Settings(_env_file=None, openai_api_key="test-key", openai_model="test-model")
        with patch("app.features.consultations.intake.OpenAI") as client:
            endpoint = client.return_value.__enter__.return_value.responses.parse
            endpoint.return_value = SimpleNamespace(status="completed", output_parsed=SimpleNamespace(
                conditions=ConfirmedConditions(personal=rule_draft.suggested_conditions.personal),
                search_topic="구직", scope="personal",
            ))
            draft = openai_condition_draft(settings, question, saved)
        self.assertEqual(draft.scope, "personal")
        self.assertEqual(draft.suggested_conditions.business, saved.business)
        self.assertTrue(all(field.startswith("personal.") for field in draft.missing_fields))

        catalog = Catalog()
        LangGraphConsultationRunner(catalog)(UUID(int=1), ConsultationRequest(
            question=question, confirmed_conditions=draft.suggested_conditions, search_topic=draft.search_topic,
        ))
        self.assertEqual([call[0] for call in catalog.calls], ["gov24"])
        self.assertEqual(prepare_conditions("가게 지원을 찾아주세요.", saved).scope, "both")

    def test_confirmed_request_uses_the_supplied_topic_including_null(self):
        def unexpected_planner(*_args):
            self.fail("A confirmed search topic should not invoke the per-source model planner")

        conditions = ConfirmedConditions(personal=PersonalConditions(residence="서울 서초구"))
        for topic in (None, "직업훈련"):
            with self.subTest(topic=topic):
                catalog = Catalog()
                runner = LangGraphConsultationRunner(catalog, search_planner=unexpected_planner)
                request = ConsultationRequest(
                    question="구직 혜택이 있나요?", confirmed_conditions=conditions, search_topic=topic,
                )
                runner(UUID(int=1), request)
                self.assertEqual(catalog.calls, [("gov24", topic, conditions)])

    def test_worker_and_cafe_owner_are_routed_by_the_current_request(self):
        employee = "중소기업에 재직 중이에요. 직업훈련 지원이 있나요?"
        owner = "카페를 3년째 운영해요. 장비 교체 지원금 있나요?"
        self.assertEqual(prepare_conditions(employee).scope, "personal")
        self.assertEqual(prepare_conditions(owner).scope, "both")
        catalog = Catalog()
        LangGraphConsultationRunner(catalog)(UUID(int=1), ConsultationRequest(
            question="장비 교체 지원금 있나요?", scope="both", search_topic="장비",
        ))
        self.assertEqual([call[0] for call in catalog.calls], ["gov24", "bizinfo"])

    def test_profile_only_questions_do_not_add_age_or_residence_words_to_search(self):
        question = "서울 서초구살고 27살이야"
        draft = prepare_conditions(question)
        self.assertEqual(draft.suggested_conditions.personal.residence, "서울 서초구")
        self.assertEqual(draft.suggested_conditions.personal.age_years, 27)
        self.assertIsNone(search_topic(question))
        self.assertIsNone(search_topic("저는 서울 서초구에 살아요. 27세입니다."))
        self.assertEqual(search_topic("서울 서초구살고 27살이야. 구직 지원이 있나요?"), "구직")

    def test_unspaced_location_is_found_by_rules_and_model_grounding(self):
        from app.features.consultations.intake import merge_conditions

        question = "난 서울서초구살고 2000년생이야 혜택알려줘"
        draft = prepare_conditions(question)
        self.assertEqual(draft.suggested_conditions.personal.residence, "서울 서초구")
        self.assertIsNone(draft.suggested_conditions.personal.age_years)
        self.assertIsNone(draft.search_topic)

        for place in ("서울서초구", "서울특별시 서초구"):
            with self.subTest(place=place):
                suggested = merge_conditions(
                    question, None, ConfirmedConditions(personal=PersonalConditions(residence=place)),
                )
                self.assertEqual(suggested.personal.residence.split()[-1], "서초구")
                self.assertIn(" ", suggested.personal.residence)

    def test_stream_emits_each_step_before_the_next_lookup(self):
        catalog = Catalog()
        request = ConsultationRequest(question="가게 지원을 찾아주세요.")
        steps = LangGraphConsultationRunner(catalog).stream_steps(UUID(int=3), request)

        self.assertEqual(next(steps).node, "PLAN")
        self.assertEqual(catalog.calls, [])
        self.assertEqual(next(steps).node, "PERSONAL")
        self.assertEqual([call[0] for call in catalog.calls], ["gov24"])
        self.assertEqual(next(steps).node, "BUSINESS")
        self.assertEqual([call[0] for call in catalog.calls], ["gov24", "bizinfo"])
        self.assertEqual([step.node for step in steps], ["VERIFY", "RESPONSE"])

    def test_terminal_menu_runs_business_recovery_and_shows_the_final_answer(self):
        output = StringIO()
        choices = ["2", "1", "2", "1", "y"]
        with patch("builtins.input", side_effect=choices), redirect_stdout(output):
            exit_code = trace_main(["--interactive"])

        self.assertEqual(exit_code, 0)
        report = output.getvalue()
        self.assertIn("음식점", report)
        self.assertIn("재조회 후 검증 통과", report)
        self.assertIn("BUSINESS", report)
        self.assertIn("RESULT | completed | template", report)
        self.assertIn("최종 자격과 신청 방법은 공고 원문", report)

    def test_terminal_menu_can_select_a_model_for_one_run(self):
        settings = Settings(_env_file=None, openai_api_key="test-key")
        output = StringIO()
        with (
            patch("builtins.input", side_effect=["1", "1", "1", "2", "n", ""]),
            patch("tests.trace_consultation.Settings", return_value=settings),
            patch("tests.trace_consultation.AgentModels", return_value=SimpleNamespace(supervise=None, plan_search=None, verify=None)),
            patch("tests.trace_consultation.openai_search_planner", return_value=lambda _source, topic: topic),
            patch("tests.trace_consultation.openai_answer_generator", return_value=lambda _items: "모델 테스트 답변"),
            redirect_stdout(output),
        ):
            exit_code = trace_main(["--interactive"])

        self.assertEqual(exit_code, 0)
        self.assertIsNone(settings.openai_model)
        self.assertIn("START | 예시 공고 | OpenAI gpt-6-luna", output.getvalue())
        self.assertIn("RESULT | completed | rag", output.getvalue())
        self.assertIn("모델 테스트 답변", output.getvalue())

    def test_specialists_plan_their_own_query_and_only_receive_their_conditions(self):
        catalog = Catalog()
        planned_sources = []

        def plan(source, _topic):
            planned_sources.append(source)
            return {"gov24": "청년 교육", "bizinfo": "소상공인 판로"}[source]

        runner = LangGraphConsultationRunner(catalog, search_planner=plan)
        request = ConsultationRequest(
            question="가게도 운영하고 있는데 키오스크 지원이 있나요?",
            confirmed_conditions={"personal": {"age_years": 29}, "business": {"industry": "food"}},
        )
        execution = runner(UUID(int=4), request)

        self.assertEqual(planned_sources, ["gov24", "bizinfo"])
        personal, business = catalog.calls
        self.assertEqual((personal[1], business[1]), ("청년 교육", "소상공인 판로"))
        self.assertEqual(personal[2].personal.age_years, 29)
        self.assertIsNone(personal[2].business)
        self.assertEqual(business[2].business.industry, "food")
        self.assertIsNone(business[2].personal)
        self.assertEqual(execution.steps[1].summary["planning_mode"], "model")

    def test_openai_planner_uses_a_separate_role_instruction_per_source(self):
        settings = Settings(_env_file=None, openai_api_key="test-key", openai_model="test-model")
        with patch("app.features.consultations.answer.OpenAI") as factory:
            parse = factory.return_value.__enter__.return_value.responses.parse
            parse.return_value = SimpleNamespace(status="completed", output_parsed=SearchTerm(query="교육"))
            planner = openai_search_planner(settings)
            self.assertEqual(planner("gov24", "교육"), "교육")
            self.assertEqual(planner("bizinfo", "교육"), "교육")

        gov24, bizinfo = [call.kwargs for call in parse.call_args_list]
        self.assertIn("개인·가구", gov24["instructions"])
        self.assertIn("소상공인·중소기업", bizinfo["instructions"])
        self.assertEqual(gov24["input"], '{"topic": "교육"}')
        self.assertFalse(gov24["store"])

    def test_specialist_retries_transient_lookup_and_verifies_recovery(self):
        class RecoveringCatalog(Catalog):
            def search(self, *, source, query, sort, page_size, conditions, restrict_region=False):
                if not self.calls:
                    self.calls.append((source, query, conditions))
                    raise DatabaseUnavailable
                return super().search(
                    source=source, query=query, sort=sort, page_size=page_size, conditions=conditions,
                    restrict_region=restrict_region,
                )

        catalog = RecoveringCatalog()
        runner = LangGraphConsultationRunner(catalog)
        execution = runner(UUID(int=5), ConsultationRequest(question="구직 혜택이 있나요?"))

        self.assertEqual([call[0] for call in catalog.calls], ["gov24", "gov24"])
        self.assertEqual(execution.response.sources[0].search_status, "ok")
        stored = trace_summary({**execution.steps[1].summary, "search_query": "사용자 입력"})
        self.assertEqual(stored["agent"], "gov24")
        self.assertEqual(stored["attempt_count"], 2)
        self.assertEqual(stored["retry_error_code"], "DATABASE_UNAVAILABLE")
        self.assertTrue(stored["recovered"])
        self.assertEqual(stored["search_query"], "사용자 입력")

    def test_unrecovered_specialist_does_not_block_the_other_source(self):
        class UnavailableBusinessCatalog(Catalog):
            def search(self, *, source, query, sort, page_size, conditions, restrict_region=False):
                if source == "bizinfo":
                    self.calls.append((source, query, conditions))
                    raise DatabaseUnavailable
                return super().search(
                    source=source, query=query, sort=sort, page_size=page_size, conditions=conditions,
                    restrict_region=restrict_region,
                )

        catalog = UnavailableBusinessCatalog()
        runner = LangGraphConsultationRunner(catalog)
        execution = runner(UUID(int=6), ConsultationRequest(question="가게 지원도 찾아주세요."))

        self.assertEqual([call[0] for call in catalog.calls], ["gov24", "bizinfo", "bizinfo"])
        self.assertEqual(execution.response.status, "partial")
        self.assertEqual([candidate.source for candidate in execution.response.candidates], ["gov24"])
        self.assertEqual(execution.steps[2].summary["attempt_count"], 2)
        self.assertFalse(execution.steps[2].summary["recovered"])
        self.assertEqual(execution.steps[2].error_code, "DATABASE_UNAVAILABLE")

    def test_generated_answer_keeps_source_unavailability_visible(self):
        runner = LangGraphConsultationRunner(Catalog(), answer_generator=lambda _candidates: "공고 요약입니다.")
        result = runner(UUID(int=2), ConsultationRequest(question="가게 지원을 찾아주세요.")).response

        self.assertEqual(result.answer_mode, "rag")
        self.assertIn("일부 출처의 공고를 조회할 수 없었어요", result.answer)
        self.assertIn("공고 요약입니다.", result.answer)

    def test_runs_graph_and_preserves_partial_source_trace_on_model_failure(self):
        catalog = Catalog()

        def fail(_candidates):
            raise RuntimeError("test provider failure")

        request = ConsultationRequest(question="음식점을 운영하는데 지원이 있나요?")
        result = LangGraphConsultationRunner(catalog, answer_generator=fail)(UUID(int=1), request)

        self.assertEqual([call[0] for call in catalog.calls], ["gov24", "bizinfo"])
        self.assertTrue(all(call[2] is None for call in catalog.calls))
        self.assertEqual(result.response.status, "partial")
        self.assertEqual(result.response.answer_mode, "template")
        self.assertEqual(result.response.candidates[0].benefit_id, "gov24.MQ")
        self.assertIn("구직 지원", result.response.answer)
        self.assertEqual([step.node for step in result.steps], ["PLAN", "PERSONAL", "BUSINESS", "VERIFY", "RESPONSE"])
        self.assertEqual(result.steps[2].status, "failed")
        self.assertEqual(result.steps[-1].status, "fallback")
        self.assertEqual(result.latest_source_runs, {"gov24": catalog.version})
