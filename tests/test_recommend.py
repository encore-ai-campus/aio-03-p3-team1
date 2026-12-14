import asyncio
from datetime import date
from types import SimpleNamespace
from unittest import TestCase

import httpx
from fastapi import FastAPI

from app.core.errors import register_error_handlers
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
        if "not selected.is_closed" in sql:
            rows = [row for row in rows if not row["is_closed"]]
        if "selected.region is null or selected.region = any" in sql:
            allowed = extra.pop(0)
            rows = [row for row in rows if row["region"] is None or row["region"] in allowed]
        if "wanted(target)" in sql:
            targets = extra.pop(0)
            rows = [row for row in rows if any(target in (row["target"] or "") for target in targets)]
        if "group by selected.source" in sql:
            return Rows([{"source": params[0][0], "count": len(rows)}])
        if "keyword(word)" in sql:
            self.ranking = tuple(extra[:3])
        return Rows(rows)


def seeker(residence="관악구"):
    return ConfirmedConditions(personal=PersonalConditions(residence=residence, employment_status="seeking"))


class RecommendationTests(TestCase):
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
