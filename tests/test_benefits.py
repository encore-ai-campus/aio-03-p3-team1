import asyncio
from contextlib import contextmanager
from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest import TestCase
from uuid import UUID

import httpx
from fastapi import FastAPI

from app.core.errors import register_error_handlers
from app.features.benefits import matching
from app.features.benefits.matching import assess_conditions
from app.features.benefits.repository import PostgresBenefitCatalog
from app.features.benefits.routes import router
from app.features.benefits.schemas import make_benefit_id
from app.features.consultations.schemas import ConfirmedConditions, PersonalConditions


VERSION_ID = UUID("10000000-0000-4000-8000-000000000001")
FAILED_ID = UUID("10000000-0000-4000-8000-000000000002")
USER_ID = UUID("10000000-0000-4000-8000-000000000003")
PUBLISHED_AT = datetime(2026, 12, 14, tzinfo=timezone.utc)
EXTERNAL_ID = "생활/지원-3"
NOTICE = {
    "source": "gov24",
    "external_id": EXTERNAL_ID,
    "title": "청년 생활 지원",
    "source_url": "https://www.gov.kr/benefits/3",
    "summary": "생활비 지원",
    "target": "청년",
    "category": "생활",
    "region": "서울",
    "agency": "서울시",
    "application_period": "12월 한 달",
    "application_deadline": date(2026, 12, 31),
    "source_updated_at": PUBLISHED_AT,
    "documents": [{"id": "proof", "title": "소득 증빙"}],
    "is_closed": False,
    "criteria": {"age_years": {"min": 19, "max": 29}},
}


class Rows:
    def __init__(self, rows):
        self.rows = rows

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class StubDatabase:
    def __init__(self, snapshots, notices, imported=None):
        self.snapshots = snapshots
        self.notices = notices
        self.imported = imported

    @contextmanager
    def connection(self):
        yield self

    def execute(self, sql, params=None):
        if sql.startswith("set transaction"):
            return Rows([])
        if "left join lateral" in sql:
            requested_sources = params[0]
            return Rows([row for row in self.snapshots if row["source"] in requested_sources])
        if "to_regclass" in sql:
            return Rows([{"table_exists": self.imported is not None}])
        if "max(imported.data_as_of)" in sql:
            return Rows([{"source": row["source"], "published_at": row["published_at"]} for row in self.imported])
        if sql.startswith("select distinct region"):
            return Rows([{"region": row["region"]} for row in self.imported])
        rows = self.imported if "public.notice as imported" in sql else self.notices
        if "selected.region = any" in sql:
            rows = [row for row in rows if row["region"] in params[5]]
        if "count(*)" in sql:
            return Rows([{"source": "gov24", "count": len(rows)}])
        return Rows(rows)


def snapshot(source, *, published=False, failed=False):
    return {
        "source": source,
        "dataset_version_id": VERSION_ID if published else None,
        "published_at": PUBLISHED_AT if published else None,
        "latest_run_id": FAILED_ID if failed else VERSION_ID if published else None,
        "latest_status": "failed" if failed else "succeeded" if published else None,
        "error_code": "FETCH_FAILED" if failed else None,
    }


class BenefitsTests(TestCase):
    def test_consultation_uses_meaningful_terms_alongside_the_original_phrase(self):
        from app.features.benefits.queries import consultation_search_terms

        self.assertEqual(consultation_search_terms("청년 혜택"), ["청년 혜택", "청년"])
        self.assertEqual(consultation_search_terms("장비 교체 지원금"), ["장비 교체 지원금", "장비", "교체"])
        self.assertIn("직업훈련", consultation_search_terms("구직"))

    def test_known_failure_takes_precedence_over_missing_values(self):
        conditions = ConfirmedConditions(personal=PersonalConditions(age_years=30))
        verdict, checks = assess_conditions(
            "gov24", {"age_years": {"max": 29}, "residence": "서울"}, conditions
        )
        self.assertEqual(verdict, "not_match")
        self.assertEqual({check.field: check.status for check in checks}, {
            "age_years": "not_match", "residence": "needs_review",
        })

    def test_unstructured_criteria_do_not_claim_eligibility(self):
        conditions = ConfirmedConditions(personal=PersonalConditions(age_years=29))
        for criteria in ({}, {"age_years": {"minn": 19}}, {"other": True}):
            with self.subTest(criteria=criteria):
                verdict, checks = assess_conditions("gov24", criteria, conditions)
                self.assertEqual(verdict, "needs_review")
                self.assertTrue(checks)

    def test_location_checks_resolve_municipality_aliases_without_guessing_ambiguous_regions(self):
        cases = [
            ("서울특별시 관악구", "서울", "match"),
            ("서울 관악구", "서울특별시 관악구", "match"),
            ("서울특별시", "서울 관악구", "needs_review"),
            ("서울 마포구", "서울특별시 관악구", "not_match"),
            ("광주", "광주광역시", "needs_review"),
            ("중구", "중구", "needs_review"),
            ("경기도 광주시", "광주광역시", "not_match"),
        ]
        for actual, criterion, expected in cases:
            with self.subTest(actual=actual, criterion=criterion):
                conditions = ConfirmedConditions(personal=PersonalConditions(residence=actual))
                verdict, _ = assess_conditions("gov24", {"residence": criterion}, conditions)
                self.assertEqual(verdict, expected)

    def test_public_source_error_replaces_unstructured_upstream_text(self):
        database = StubDatabase([{
            **snapshot("gov24", published=True, failed=True), "error_code": "failed at internal host with credentials",
        }, snapshot("bizinfo", failed=True)], [])
        page = PostgresBenefitCatalog(database).search()
        self.assertEqual(page.sources[0].error_code, "COLLECTION_FAILED")
        self.assertEqual(page.sources[1].error_code, "FETCH_FAILED")

    def test_location_ranking_uses_the_most_specific_known_locality(self):
        conditions = ConfirmedConditions(personal=PersonalConditions(residence="서울특별시 관악구"))
        self.assertEqual(matching.location_rank_token("gov24", conditions), "관악구")
        self.assertIsNone(matching.location_rank_token("bizinfo", conditions))
        ambiguous = ConfirmedConditions(personal=PersonalConditions(residence="광주"))
        self.assertIsNone(matching.location_rank_token("gov24", ambiguous))

    def test_public_search_distinguishes_empty_previous_and_unavailable(self):
        database = StubDatabase([snapshot("gov24", published=True, failed=True), snapshot("bizinfo")], [])
        page = PostgresBenefitCatalog(database).search()
        self.assertEqual(page.total, 0)
        self.assertEqual([(source.source, source.search_status, source.freshness) for source in page.sources], [
            ("gov24", "empty", "previous"), ("bizinfo", "unavailable", "unavailable"),
        ])
        self.assertEqual(page.latest_source_runs, {"gov24": FAILED_ID})

    def test_consultation_region_filters_before_count_and_pagination(self):
        regions = (
            "서울특별시 서초구", "서울특별시", "전국", "서울 관악구", "강원특별자치도", "충청남도",
            "경기도", "경기도 수원시", "경기도 용인시", "부산 중구", "서울특별시 중구", None,
            "전남광주통합특별시", "전남광주통합특별시 목포시",
        )
        imported = [
            {**NOTICE, "published_at": PUBLISHED_AT, "external_id": str(index), "region": region}
            for index, region in enumerate(regions)
        ]
        catalog = PostgresBenefitCatalog(StubDatabase([snapshot("gov24")], [], imported))
        cases = {
            "서울서초구": {"서울특별시 서초구", "서울특별시", "전국"},
            "경기도수원시": {"경기도 수원시", "경기도", "전국"},
            "서초구": {"서울특별시 서초구", "서울특별시", "전국"},
            "경기 수원시": {"경기도 수원시", "경기도", "전국"},
            "부산광역시 중구": {"부산 중구", "전국"},
            "중구": {"전국"},
            "전남광주통합특별시 목포시": {"전남광주통합특별시 목포시", "전남광주통합특별시", "전국"},
        }
        for location, expected in cases.items():
            with self.subTest(location=location):
                conditions = ConfirmedConditions(personal=PersonalConditions(residence=location))
                page = catalog.search(source="gov24", conditions=conditions, restrict_region=True)
                self.assertEqual({item.region for item in page.items}, expected)
                self.assertEqual(page.total, len(expected))

        conditions = ConfirmedConditions(personal=PersonalConditions(residence="서초구"))
        unfiltered = catalog.search(source="gov24", conditions=conditions)
        self.assertEqual(unfiltered.total, len(regions))

    def test_every_province_supports_prefixed_locality_and_area_wide_notices(self):
        from app.core.regions import MUNICIPALITY_ALIASES, eligible_notice_regions

        for municipality, aliases in MUNICIPALITY_ALIASES.items():
            with self.subTest(municipality=municipality):
                label = next(iter(aliases), municipality)
                residence = f"{label} 예시구"
                regions = ["전국", municipality, f"{municipality} 예시구", f"{municipality} 이웃구", None]
                self.assertEqual(set(eligible_notice_regions(residence, regions)), set(regions[:3]))

    def test_detail_uses_a_stable_url_safe_id_and_has_document_data(self):
        database = StubDatabase([snapshot("gov24", published=True)], [], [{
            **NOTICE, "archived": False, "published_at": PUBLISHED_AT,
        }])
        catalog = PostgresBenefitCatalog(database)
        benefit_id = make_benefit_id("gov24", EXTERNAL_ID)
        self.assertRegex(benefit_id, r"^[a-z0-9]+\.[A-Za-z0-9_-]+$")
        self.assertNotEqual(benefit_id, make_benefit_id("bizinfo", EXTERNAL_ID))
        detail = catalog.get(benefit_id)
        self.assertEqual(detail.benefit_id, benefit_id)
        self.assertEqual(detail.external_id, EXTERNAL_ID)
        self.assertEqual(detail.documents[0].title, "소득 증빙")
        self.assertIsNone(catalog.get("gov24.invalid.id"))

    def test_unknown_document_kinds_are_read_as_documents_to_submit(self):
        documents = [
            {"id": "memo-1", "title": "신청서", "kind": "memo", "group": "유의사항 확인서", "optional": True},
            {"id": "official-1", "title": "주민등록초본", "kind": "official"},
            {"id": "plain", "title": "통장 사본", "kind": None},
        ]
        database = StubDatabase([snapshot("gov24", published=True)], [], [{
            **NOTICE, "archived": False, "published_at": PUBLISHED_AT, "documents": documents,
        }])
        catalog = PostgresBenefitCatalog(database)
        with self.assertLogs("app.features.benefits.schemas", level="WARNING"):
            page = catalog.search(source="gov24")
        self.assertEqual([item.kind for item in page.items[0].documents], ["submit", "official", "submit"])
        detail = catalog.get(make_benefit_id("gov24", EXTERNAL_ID))
        self.assertEqual(detail.documents[0].group, "유의사항 확인서")
        self.assertEqual(detail.documents[0].kind, "submit")

    def test_imported_notices_are_available_before_first_versioned_collection(self):
        imported = [{
            **NOTICE, "published_at": PUBLISHED_AT, "source_url": "https://plus.gov.kr/benefits/3",
            "criteria": [{"raw_text": "기관 공고 참고"}], "agency_type": "지방자치단체",
            "apply_method": "온라인 신청", "deadline_type": "period",
        }]
        catalog = PostgresBenefitCatalog(StubDatabase([snapshot("gov24"), snapshot("bizinfo")], [], imported))
        page = catalog.search(source="gov24")
        self.assertEqual(page.total, 1)
        source = page.sources[0]
        self.assertEqual((source.search_status, source.freshness, source.collected_at), ("ok", "latest_verified", PUBLISHED_AT))
        self.assertIsNone(source.dataset_version_id)
        self.assertEqual(page.latest_source_runs, {})
        item = catalog.get(page.items[0].benefit_id)
        self.assertEqual(item.apply_method, "온라인 신청")
        self.assertEqual(item.verdict, "needs_review")
        self.assertEqual(catalog.search(source="gov24", sort="match", verdict="match").total, 0)
        self.assertEqual(catalog.search(source="gov24", verdict="needs_review").total, 1)

    def test_api_loads_conditions_only_for_authenticated_requests(self):
        database = StubDatabase([snapshot("gov24", published=True)], [], [{**NOTICE, "published_at": PUBLISHED_AT}])
        app = FastAPI()
        register_error_handlers(app)
        app.state.benefits = PostgresBenefitCatalog(database)
        app.state.authenticator = lambda token: {"owner": USER_ID}[token]

        def get_conditions(user_id):
            self.assertEqual(user_id, USER_ID)
            return ConfirmedConditions(personal=PersonalConditions(age_years=29, residence="서울"))

        app.state.user_state = SimpleNamespace(get_conditions=get_conditions)
        app.include_router(router)

        async def read():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                guest = await client.get("/api/v1/benefits?kind=personal")
                owner = await client.get("/api/v1/benefits?kind=personal&sort=match", headers={
                    "Authorization": "Bearer owner",
                })
                return guest, owner

        guest, owner = asyncio.run(read())
        self.assertEqual(guest.status_code, 200)
        self.assertEqual(guest.json()["items"][0]["verdict"], "needs_review")
        self.assertEqual(owner.status_code, 200)
        self.assertEqual(owner.json()["items"][0]["verdict"], "match")
        self.assertNotIn("latest_source_runs", owner.json())
