import asyncio
from datetime import date
from types import SimpleNamespace
from unittest import TestCase

import httpx
from fastapi import FastAPI

from app.core.errors import register_error_handlers
from app.features.benefits.matching import assess_conditions, parse_support_codes, support_code_checks
from app.features.benefits.recommend import keywords_for, plan_recommendation
from app.features.benefits.repository import PostgresBenefitCatalog
from app.features.benefits.routes import router
from app.features.consultations.schemas import BusinessConditions, ConfirmedConditions, PersonalConditions
from test_benefits import NOTICE, PUBLISHED_AT, USER_ID, Rows, StubDatabase, snapshot


REGIONS = ["서울특별시 관악구", "서울특별시", "전국", "서울특별시 서초구", "부산광역시", None]


def notice(index, **values):
    return {**NOTICE, "published_at": PUBLISHED_AT, "external_id": str(index), "criteria": {}, **values}


class RecommendDatabase(StubDatabase):
    """Applies the recommendation filters the way Postgres would, and records the ranking parameters."""

    def __init__(self, imported):
        super().__init__([snapshot("gov24"), snapshot("bizinfo")], [], imported)
        self.ranking = None

    def execute(self, sql, params=None):
        if "public.notice as imported" not in sql or "max(imported.data_as_of)" in sql:
            return super().execute(sql, params)
        rows = [row for row in self.imported if row["source"] in params[0]]
        extra = list(params[5:])
        if "and selected.region = any" in sql:
            allowed = extra.pop(0)
            rows = [row for row in rows if row["region"] in allowed]
        if "not selected.is_closed" in sql:
            rows = [row for row in rows if not row["is_closed"]]
        if "selected.region is null or selected.region = any" in sql:
            allowed = extra.pop(0)
            rows = [row for row in rows if row["region"] is None or row["region"] in allowed]
        if "wanted(target)" in sql:
            targets = extra.pop(0)
            rows = [row for row in rows if any(target in (row["target"] or "") for target in targets)]
        if "starts_with(code.value, 'JA0110=')" in sql:
            age = extra.pop(0)
            extra.pop(0)
            rows = [row for row in rows if age_allowed(row.get("criteria"), age)]
        if "group by selected.source" in sql:
            return Rows([{"source": params[0][0], "count": len(rows)}])
        if "keyword(word)" in sql:
            self.ranking = tuple(extra[:3])
        return Rows(rows)


def age_allowed(criteria, age):
    _, values = parse_support_codes(criteria)
    return values.get("JA0110", 0) <= age <= values.get("JA0111", 200)


def seeker(residence="관악구"):
    return ConfirmedConditions(personal=PersonalConditions(residence=residence, employment_status="seeking"))


class RecommendationTests(TestCase):
    def test_relevant_job_notice_precedes_earlier_appliance_and_excludes_known_mismatch(self):
        imported = [
            notice(1, title="고효율 LED 지원", summary="전기요금 절감", target="개인", region="전국",
                   application_deadline=date(2026, 12, 16)),
            notice(2, title="면접 정장 지원", summary="취업 준비 지원", target="개인", region="전국",
                   application_deadline=date(2026, 12, 30)),
            notice(3, title="취업 교육", summary="직업 훈련", target="개인", region="전국",
                   criteria={"age_years": {"min": 65}}),
        ]
        conditions = person(residence="관악구", age_years=29, employment_status="seeking")
        catalog = PostgresBenefitCatalog(RecommendDatabase(imported))
        for options in ({"recommend": True}, {"restrict_region": True}):
            page = catalog.search(source="gov24", conditions=conditions, sort="match", page_size=1, **options)
            self.assertEqual(page.items[0].external_id, "2")
            self.assertEqual(page.total, 2)
            self.assertTrue(any("면접" in reason for reason in page.items[0].recommendation_reasons))
            second = catalog.search(source="gov24", conditions=conditions, sort="match", page_size=1, page=2, **options)
            self.assertEqual(second.items[0].external_id, "1")

    def test_plan_splits_eligible_regions_by_specificity(self):
        plan = plan_recommendation("gov24", seeker(), REGIONS)
        self.assertEqual(set(plan.allowed_regions), {"서울특별시 관악구", "서울특별시", "전국"})
        self.assertEqual(plan.local_regions, ["서울특별시 관악구"])
        self.assertEqual(plan.province_regions, ["서울특별시"])
        self.assertTrue(plan.personal_target)
        self.assertIn("구직", plan.keywords)

    def test_plan_without_location_does_not_filter_regions(self):
        conditions = ConfirmedConditions(personal=PersonalConditions(employment_status="student"))
        plan = plan_recommendation("gov24", conditions, REGIONS)
        self.assertIsNone(plan.allowed_regions)
        self.assertIn("장학", plan.keywords)

    def test_keywords_follow_the_source_profile(self):
        conditions = ConfirmedConditions(
            personal=PersonalConditions(housing_status="rent"), business=BusinessConditions(industry="food"),
        )
        self.assertIn("월세", keywords_for("gov24", conditions))
        self.assertIn("음식", keywords_for("bizinfo", conditions))
        self.assertEqual(keywords_for("bizinfo", ConfirmedConditions()), [])

    def test_recommend_filters_region_target_and_closed_notices(self):
        imported = [
            notice(1, region="서울특별시 관악구", target="개인"),
            notice(2, region="서울특별시", target="가구"),
            notice(3, region="전국", target="개인||소상공인"),
            notice(4, region=None, target="개인"),
            notice(5, region="부산광역시", target="개인"),
            notice(6, region="서울특별시 관악구", target="법인/시설/단체"),
            notice(7, region="서울특별시 관악구", target="개인", is_closed=True, application_deadline=date(2026, 1, 1)),
        ]
        database = RecommendDatabase(imported)
        page = PostgresBenefitCatalog(database).search(source="gov24", conditions=seeker(), recommend=True)

        self.assertEqual([item.external_id for item in page.items], ["1", "2", "3", "4"])
        self.assertEqual(page.total, 4)
        self.assertEqual(database.ranking[0], ["서울특별시 관악구"])
        self.assertEqual(database.ranking[1], ["서울특별시"])
        self.assertIn("구직", database.ranking[2])

        first, nationwide = page.items[0], page.items[2]
        self.assertEqual(first.verdict, "needs_review")
        self.assertEqual(
            [(check.field, check.status) for check in first.checks],
            [("residence", "match"), ("target", "match"), ("original", "needs_review")],
        )
        self.assertEqual(first.checks[0].reason, "서울특별시 관악구 공고예요.")
        self.assertEqual(nationwide.checks[0].reason, "전국 대상 공고예요.")

    def test_without_recommend_or_conditions_the_list_is_unchanged(self):
        imported = [notice(1, region="부산광역시", target="법인/시설/단체", is_closed=True)]
        catalog = PostgresBenefitCatalog(RecommendDatabase(imported))
        self.assertEqual(catalog.search(source="gov24", conditions=seeker()).total, 1)
        self.assertEqual(catalog.search(source="gov24", recommend=True).total, 1)

    def test_api_personalizes_only_for_signed_in_recommendations(self):
        imported = [notice(1, region="서울특별시 관악구", target="개인"), notice(2, region="부산광역시", target="개인")]
        app = FastAPI()
        register_error_handlers(app)
        app.state.benefits = PostgresBenefitCatalog(RecommendDatabase(imported))
        app.state.authenticator = lambda token: {"owner": USER_ID}[token]
        app.state.user_state = SimpleNamespace(get_conditions=lambda user_id: seeker())
        app.include_router(router)

        async def read():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                url = "/api/v1/benefits?kind=personal&recommended=true"
                guest = await client.get(url)
                owner = await client.get(url, headers={"Authorization": "Bearer owner"})
                browse = await client.get("/api/v1/benefits?kind=personal", headers={"Authorization": "Bearer owner"})
                return guest, owner, browse

        guest, owner, browse = asyncio.run(read())
        self.assertEqual(guest.json()["total"], 2)
        self.assertEqual(owner.json()["total"], 1)
        self.assertEqual(owner.json()["items"][0]["checks"][0]["field"], "residence")
        self.assertEqual(browse.json()["total"], 2)



def person(**values):
    return ConfirmedConditions(personal=PersonalConditions(**values))


class SupportCodeTests(TestCase):
    def test_parse_keeps_flags_and_appended_age(self):
        flags, values = parse_support_codes(["JA0101", "JA0327", "JA0110=19", "JA0111=34", 5, "JA0110=x"])
        self.assertEqual(flags, {"JA0101", "JA0327"})
        self.assertEqual(values, {"JA0110": 19, "JA0111": 34})

    def test_age_range_matches_rejects_or_asks(self):
        codes = ["JA0110=19", "JA0111=34"]
        self.assertEqual(assess_conditions("gov24", codes, person(age_years=29))[0], "match")
        verdict, checks = assess_conditions("gov24", codes, person(age_years=40))
        self.assertEqual((verdict, checks[0].reason), ("not_match", "만 19~34세만 신청할 수 있어요."))
        self.assertEqual(assess_conditions("gov24", codes, person())[0], "needs_review")

    def test_open_age_and_codes_alone_do_not_claim_a_match(self):
        verdict, checks = assess_conditions("gov24", ["JA0110=0", "JA0111=120"], person(age_years=29))
        self.assertEqual((verdict, checks[0].field), ("needs_review", "original"))

    def test_status_and_household_flags(self):
        codes = ["JA0327", "JA0404", "JA0110=19", "JA0111=39"]
        verdict, checks = assess_conditions("gov24", codes, person(age_years=29, employment_status="seeking", household_type="one"))
        self.assertEqual(verdict, "match")
        self.assertEqual([check.field for check in checks], ["age_years", "employment_status", "household_type"])
        # A trait the saved profile does not carry is never treated as a mismatch.
        verdict, _ = assess_conditions("gov24", codes, person(age_years=29, employment_status="working"))
        self.assertEqual(verdict, "needs_review")

    def test_restricted_gender_or_income_needs_review(self):
        checks = support_code_checks(["JA0102", "JA0201", "JA0110=19", "JA0111=39"], person(age_years=29))
        self.assertEqual({check.field: check.status for check in checks}, {
            "age_years": "match", "gender": "needs_review", "income_code": "needs_review",
        })

    def test_recommend_drops_age_mismatches_and_reports_matches(self):
        imported = [
            notice(1, region="서울특별시 관악구", target="개인", criteria=["JA0327", "JA0110=19", "JA0111=39"]),
            notice(2, region="서울특별시 관악구", target="개인", criteria=["JA0327", "JA0110=65", "JA0111=120"]),
            notice(3, region="전국", target="개인", criteria=["JA0110=0", "JA0111=120"]),
        ]
        conditions = person(residence="관악구", age_years=29, employment_status="seeking")
        page = PostgresBenefitCatalog(RecommendDatabase(imported)).search(source="gov24", conditions=conditions, recommend=True)
        self.assertEqual([item.external_id for item in page.items], ["1", "3"])
        first, second = page.items
        self.assertEqual(first.verdict, "match")
        self.assertEqual([check.field for check in first.checks], ["residence", "target", "age_years", "employment_status"])
        self.assertEqual(second.verdict, "needs_review")
        self.assertEqual(second.checks[-1].field, "original")

    def test_recommend_lists_matches_before_closer_regions_that_need_review(self):
        imported = [
            notice(1, region="서울특별시 관악구", target="개인", criteria=["JA0110=0", "JA0111=120"]),
            notice(2, region="서울특별시", target="개인", criteria=["JA0110=0", "JA0111=120"]),
            notice(3, region="전국", target="개인", criteria=["JA0110=19", "JA0111=39"]),
        ]
        conditions = person(residence="관악구", age_years=29)
        catalog = PostgresBenefitCatalog(RecommendDatabase(imported))
        page = catalog.search(source="gov24", conditions=conditions, recommend=True)
        self.assertEqual([(item.external_id, item.verdict) for item in page.items], [
            ("3", "match"), ("1", "needs_review"), ("2", "needs_review"),
        ])
        second = catalog.search(source="gov24", conditions=conditions, recommend=True, page=2, page_size=2)
        self.assertEqual([item.external_id for item in second.items], ["2"])
        self.assertEqual(second.total, 3)

    def test_match_filter_judges_every_candidate_like_recommendations(self):
        imported = [
            notice(1, region="서울특별시 관악구", target="개인", criteria=["JA0110=0", "JA0111=120"]),
            notice(2, region="전국", target="개인", criteria=["JA0110=19", "JA0111=39"]),
            notice(3, region="부산광역시", target="개인", criteria=["JA0110=19", "JA0111=39"]),
            notice(4, region="전국", target="개인", criteria=["JA0110=60", "JA0111=120"]),
            notice(5, region="전국", target="개인", criteria=["JA0110=19", "JA0111=39"]),
        ]
        conditions = person(residence="관악구", age_years=29)
        catalog = PostgresBenefitCatalog(RecommendDatabase(imported))
        page = catalog.search(source="gov24", conditions=conditions, verdict="match")
        self.assertEqual({item.external_id for item in page.items}, {"2", "5"})
        self.assertTrue(all(item.verdict == "match" for item in page.items))
        self.assertEqual(page.total, 2)
        second = catalog.search(source="gov24", conditions=conditions, verdict="match", page=2, page_size=1)
        self.assertEqual(len(second.items), 1)
        self.assertEqual(second.total, 2)

    def test_match_filter_without_conditions_stays_empty(self):
        imported = [notice(1, region="전국", target="개인", criteria=["JA0110=19", "JA0111=39"])]
        catalog = PostgresBenefitCatalog(RecommendDatabase(imported))
        page = catalog.search(source="gov24", verdict="match")
        self.assertEqual((page.items, page.total), ([], 0))
