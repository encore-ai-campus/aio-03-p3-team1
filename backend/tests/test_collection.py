import asyncio
from datetime import date, datetime, timezone
from unittest import TestCase
from uuid import UUID, uuid4

import httpx

from app.core.config import Settings
from app.core.database import DatabaseUnavailable
from app.features.collection.mapping import to_notice
from app.features.collection.service_details import to_bizinfo_details, to_details
from app.features.notices.repository import SourceStatus
from app.features.notices.schemas import Notice, SourceVersion
from app.main import create_app


ADMIN = {"X-Collection-Token": "admin-token"}
GOV24_ITEMS = [
    {"서비스ID": "G1", "서비스명": "청년 월세 지원", "서비스목적요약": "청년 주거비 부담 완화",
     "지원대상": "만 19~34세 무주택 청년", "사용자구분": "개인", "신청기한": "2099.12.31까지",
     "상세조회URL": "https://www.gov.kr/portal/rcvfvrSvc/dtlEx/G1", "수정일시": "20261201093000"},
    {"서비스ID": "G2", "서비스명": "소상공인 경영안정자금", "지원대상": "소상공인",
     "사용자구분": "소상공인||법인/시설/단체", "신청기한": "상시신청"},
    {"서비스ID": "G3", "서비스명": "마감된 출산 지원", "사용자구분": "가구", "신청기한": "2020-01-31"},
    {"서비스명": "ID 없는 항목"},
]
BIZINFO_ITEMS = [
    {"pblancId": "PBLN_1", "pblancNm": "창업기업 수출 바우처", "pblancUrl": "/sii/siia/selectSIIA200Detail.do?pblancId=PBLN_1",
     "bsnsSumryCn": "수출 초기 기업 지원", "trgetNm": "중소기업", "reqstBeginEndDe": "20261201 ~ 20991231",
     "pldirSportRealmLclasCodeNm": "수출"},
]


class MemoryCollectionStore:
    """Plays both repositories: collection writes and notice search over one `notice` table."""

    def __init__(self):
        self.runs, self.source_runs, self.notice = {}, {}, {}
        self.fail_publish = False

    def load(self, source, items, as_of):
        """Rows bulk-loaded outside the API, with no collection run."""
        for item in items:
            record = to_notice(source, item)
            self.notice[(source, record.source_id)] = (record, as_of)

    # collection
    def start_run(self, github_run_id, github_run_attempt):
        run_id = uuid4()
        self.runs[run_id] = {"status": "running", "github_run_id": github_run_id}
        return run_id

    def start_source(self, run_id, source):
        source_run_id = uuid4()
        self.source_runs[source_run_id] = {"run_id": run_id, "source": source, "status": "running",
                                           "published_at": None, "finished_at": None, "attempt": None}
        return source_run_id

    def publish_source(self, source_run_id, notices):
        if self.fail_publish:
            raise RuntimeError("db write failed")
        now = datetime.now(timezone.utc)
        for record in notices:
            self.notice[(record.source, record.source_id)] = (record, now)
        self.source_runs[source_run_id].update(status="succeeded", published_at=now, finished_at=now,
                                               attempt=("succeeded", "passed", None))

    def fail_source(self, source_run_id, error_code, *, fetched):
        self.source_runs[source_run_id].update(
            status="failed", finished_at=datetime.now(timezone.utc), error_code=error_code,
            attempt=("succeeded" if fetched else "failed", "failed" if fetched else "skipped", error_code),
        )

    def finish_run(self, run_id, status):
        self.runs[run_id]["status"] = status

    # search
    def source_status(self):
        result = {}
        for source in ("gov24", "bizinfo"):
            runs = [(rid, r) for rid, r in self.source_runs.items() if r["source"] == source]
            published = max((x for x in runs if x[1]["published_at"]), key=lambda x: x[1]["published_at"], default=None)
            done = max((x for x in runs if x[1]["finished_at"]), key=lambda x: x[1]["finished_at"], default=None)
            rows = [as_of for (src, _), (_, as_of) in self.notice.items() if src == source]
            version = None
            if rows:
                version = SourceVersion(source=source, notice_count=len(rows), collected_at=max(rows),
                                        dataset_version_id=published[0] if published else None,
                                        latest_attempt_failed=bool(done) and done[1]["status"] == "failed")
            result[source] = SourceStatus(source, version, done[0] if done else None)
        return result

    def search(self, query):
        found = []
        for (source, _), (n, _) in self.notice.items():
            if source not in query.sources:
                continue
            text = " ".join(filter(None, [n.title, n.summary, n.target, n.category, n.agency, n.region]))
            hits = [term in text for term in query.terms]
            if query.terms and not (all(hits) if query.match_all else any(hits)):
                continue
            if query.audience and query.audience not in n.audiences:
                continue
            if not query.include_closed and n.deadline_end and n.deadline_end < date.today():
                continue
            found.append(Notice(
                source=source, external_id=n.source_id, title=n.title, source_url=n.url, agency=n.agency,
                target_text=n.target, summary_text=n.summary, region=n.region, category=n.category,
                deadline_type=n.deadline_type, deadline_text=n.deadline_text, deadline=n.deadline_end,
                audiences=n.audiences,
            ))
        return len(found), found[query.offset:query.offset + query.limit]


class ReadyDatabase:
    def ready(self):
        return True


class Client:
    def __init__(self, app):
        self.app = app

    def request(self, method, path, **kwargs):
        async def send():
            transport = httpx.ASGITransport(app=self.app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test.local") as client:
                return await client.request(method, path, **kwargs)
        return asyncio.run(send())


def provider(gov24=None, bizinfo=None, seen=None):
    def handler(request):
        if seen is not None:
            seen.append(request)
        if request.url.host == "api.odcloud.kr":
            if isinstance(gov24, Exception):
                raise gov24
            page, size = int(request.url.params["page"]), int(request.url.params["perPage"])
            items = (gov24 or [])[(page - 1) * size:page * size]
            return httpx.Response(200, json={"totalCount": len(gov24 or []), "data": items})
        if isinstance(bizinfo, Exception):
            raise bizinfo
        if isinstance(bizinfo, httpx.Response):
            return bizinfo
        return httpx.Response(200, json={"response": {"header": {"resultCode": "00"},
                                                       "body": {"totalCount": len(bizinfo or []), "items": bizinfo or []}}})
    return handler


class CollectionApiTests(TestCase):
    def setUp(self):
        self.store = MemoryCollectionStore()
        self.settings = Settings(_env_file=None, gov24_service_key="gov%2Bkey", bizinfo_service_key="biz-key",
                                 collection_admin_token="admin-token")

    def client(self, handler, settings=None):
        def factory():
            return httpx.Client(transport=httpx.MockTransport(handler))
        return Client(create_app(
            settings=settings or self.settings, database=ReadyDatabase(), repository=object(),
            notice_repository=self.store, collection_repository=self.store,
            collection_client_factory=factory,
        ))

    def collect(self, client, **body):
        return client.request("POST", "/api/v1/collections", json=body or None, headers=ADMIN)

    def test_collection_requires_the_admin_token(self):
        client = self.client(provider(GOV24_ITEMS, BIZINFO_ITEMS))
        for headers in ({}, {"X-Collection-Token": "wrong"}):
            response = client.request("POST", "/api/v1/collections", headers=headers)
            self.assertEqual(response.status_code, 401)
        disabled = self.client(provider(), Settings(_env_file=None))
        self.assertEqual(disabled.request("POST", "/api/v1/collections", headers=ADMIN).status_code, 503)
        self.assertEqual(self.store.runs, {})

    def test_collects_pages_and_upserts_each_source(self):
        seen = []
        client = self.client(provider(GOV24_ITEMS, BIZINFO_ITEMS, seen))
        response = self.collect(client, pages=3, per_page=2)
        self.assertEqual(response.status_code, 201, response.text)
        result = response.json()
        self.assertEqual(result["status"], "succeeded")
        gov24, bizinfo = result["sources"]
        self.assertEqual((gov24["fetched_count"], gov24["notice_count"], gov24["skipped_count"]), (4, 3, 1))
        self.assertEqual(bizinfo["notice_count"], 1)
        gov_requests = [r for r in seen if r.url.host == "api.odcloud.kr"]
        self.assertEqual([r.url.params["page"] for r in gov_requests], ["1", "2"])  # stops at totalCount
        self.assertEqual(gov_requests[0].url.params["serviceKey"], "gov+key")
        self.assertNotIn("gov", response.text.replace("gov24", ""))  # no key in the response

    def test_failed_source_keeps_existing_rows_for_search(self):
        self.collect(self.client(provider(GOV24_ITEMS, BIZINFO_ITEMS)))
        client = self.client(provider(GOV24_ITEMS, httpx.ReadTimeout("slow")))
        result = self.collect(client).json()
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["sources"][1]["error_code"], "SOURCE_TIMEOUT")
        failed = self.store.source_runs[UUID(result["sources"][1]["source_run_id"])]
        self.assertEqual(failed["attempt"], ("failed", "skipped", "SOURCE_TIMEOUT"))

        search = client.request("GET", "/api/v1/notices", params={"target": "사업자"}).json()
        titles = {item["title"] for item in search["items"]}
        self.assertEqual(titles, {"소상공인 경영안정자금", "창업기업 수출 바우처"})
        bizinfo = next(s for s in search["sources"] if s["source"] == "bizinfo")
        self.assertTrue(bizinfo["latest_attempt_failed"])

    def test_error_codes_for_gateway_error_empty_result_and_missing_key(self):
        gateway_error = httpx.Response(200, text="<OpenAPI_ServiceResponse><cmmMsgHeader><returnReasonCode>30"
                                                 "</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>")
        result = self.collect(self.client(provider([{"서비스명": "ID 없음"}], gateway_error))).json()
        self.assertEqual(result["status"], "failed")
        self.assertEqual([s["error_code"] for s in result["sources"]], ["NO_VALID_NOTICES", "SOURCE_API_ERROR"])
        gov_run = self.store.source_runs[UUID(result["sources"][0]["source_run_id"])]
        self.assertEqual(gov_run["attempt"], ("succeeded", "failed", "NO_VALID_NOTICES"))

        no_key = Settings(_env_file=None, collection_admin_token="admin-token")
        def handler(_request):
            self.fail("a missing key must not call the provider")
        result = self.collect(self.client(handler, no_key), sources=["bizinfo"]).json()
        self.assertEqual(result["sources"][0]["error_code"], "SOURCE_KEY_MISSING")

    def test_database_write_failure_is_recorded_as_a_failed_source(self):
        self.store.fail_publish = True
        result = self.collect(self.client(provider(GOV24_ITEMS, BIZINFO_ITEMS))).json()
        self.assertEqual(result["status"], "failed")
        self.assertEqual({s["error_code"] for s in result["sources"]}, {"NOTICE_WRITE_FAILED"})


class NoticeSearchTests(TestCase):
    def setUp(self):
        self.store = MemoryCollectionStore()
        settings = Settings(_env_file=None, gov24_service_key="g", bizinfo_service_key="b",
                            collection_admin_token="admin-token")
        self.app = create_app(
            settings=settings, database=ReadyDatabase(), repository=object(),
            notice_repository=self.store, collection_repository=self.store,
            collection_client_factory=lambda: httpx.Client(transport=httpx.MockTransport(provider(GOV24_ITEMS, BIZINFO_ITEMS))),
        )
        self.client = Client(self.app)

    def search(self, **params):
        return self.client.request("GET", "/api/v1/notices", params=params)

    def test_search_before_any_collection_is_empty(self):
        self.assertEqual(self.search().json(), {"total": 0, "items": [], "sources": []})

    def test_search_reads_bulk_loaded_rows_without_a_collection_run(self):
        self.store.load("gov24", GOV24_ITEMS[:2], datetime(2026, 12, 13, 3, 49, tzinfo=timezone.utc))
        result = self.search(keyword="월세").json()
        self.assertEqual([i["external_id"] for i in result["items"]], ["G1"])
        self.assertEqual(result["sources"], [{
            "source": "gov24", "notice_count": 2, "collected_at": "2026-12-13T03:49:00Z",
            "dataset_version_id": None, "latest_attempt_failed": False,
        }])

    def test_search_filters_by_keyword_target_and_deadline(self):
        self.client.request("POST", "/api/v1/collections", headers=ADMIN)
        personal = self.search(target="일반").json()
        self.assertEqual([i["external_id"] for i in personal["items"]], ["G1"])  # G3 is closed
        self.assertEqual(self.search(target="일반", include_closed="true").json()["total"], 2)
        self.assertEqual([i["external_id"] for i in self.search(keyword="수출 바우처").json()["items"]], ["PBLN_1"])
        self.assertEqual(self.search(keyword="수출 청년").json()["total"], 0)
        item = self.search(source="bizinfo").json()["items"][0]
        self.assertEqual(item["source_url"], "https://www.bizinfo.go.kr/sii/siia/selectSIIA200Detail.do?pblancId=PBLN_1")
        self.assertEqual(self.search(target="기타").status_code, 422)

    def test_search_reports_database_outage(self):
        def unavailable():
            raise DatabaseUnavailable
        self.store.source_status = unavailable
        response = self.search()
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["error"]["code"], "SEARCH_UNAVAILABLE")


class MappingAndRunnerTests(TestCase):
    def test_mapping_reads_both_sources(self):
        gov = to_notice("gov24", GOV24_ITEMS[1])
        self.assertEqual((gov.target, gov.audiences), ("소상공인||법인/시설/단체", ["business"]))
        self.assertEqual(gov.url, "https://www.gov.kr/portal/rcvfvrSvc/dtlEx/G2")
        self.assertEqual((gov.deadline_end, gov.deadline_type), (None, "상시신청"))
        self.assertEqual(to_notice("gov24", GOV24_ITEMS[0]).deadline_end, date(2099, 12, 31))
        self.assertEqual(to_notice("gov24", {"서비스ID": "X", "서비스명": "t", "사용자구분": "개인||소상공인"}).audiences,
                         ["personal", "business"])
        biz = to_notice("bizinfo", BIZINFO_ITEMS[0])
        self.assertEqual((biz.deadline_end, biz.deadline_type, biz.category, biz.audiences),
                         (date(2099, 12, 31), "기간설정", "수출", ["business"]))
        self.assertIsNone(to_notice("gov24", GOV24_ITEMS[3]))


class ServiceDetailTests(TestCase):
    def test_documents_become_checklist_items_with_kind_group_and_url(self):
        documents, url = to_details({
            "구비서류": "<사업주 융자>\n○ 융자 신청서\n1-2. 사업자등록증, 신분증\n해당없음",
            "본인확인필요구비서류": "해당없음",
            "공무원확인구비서류": "○ 주민등록표 등본",
            "온라인신청사이트URL": " https://www.gov.kr/apply ",
        })
        self.assertEqual(
            [(d["title"], d["kind"], d.get("group")) for d in documents],
            [("융자 신청서", "submit", "사업주 융자"), ("사업자등록증", "submit", "사업주 융자"),
             ("신분증", "submit", "사업주 융자"), ("주민등록표 등본", "official", None)],
        )
        self.assertEqual(url, "https://www.gov.kr/apply")
        # The same text always gives the same ids, so saved checks survive a re-run.
        self.assertEqual(documents, to_details({"구비서류": "<사업주 융자>\n○ 융자 신청서\n1-2. 사업자등록증, 신분증",
                                                "공무원확인구비서류": "○ 주민등록표 등본"})[0])

    def test_empty_documents_and_non_web_urls_are_dropped(self):
        self.assertEqual(to_details({"구비서류": "해당없음", "온라인신청사이트URL": "방문 신청"}), ([], None))

    def test_headings_and_rules_are_not_checklist_items(self):
        documents, _ = to_details({"구비서류": (
            "○ 공통서류\n - 주민등록등본 1부\n  * 성함이 일치해야 함\n"
            "○ 유의사항\n - 간이영수증 불인정, 이사, 중개보수 등 비용임을 확인할 수 있어야 함"
        )})
        self.assertEqual(
            [(d["title"], d["kind"], d.get("group")) for d in documents],
            [("주민등록등본 1부", "submit", "공통서류"), ("성함이 일치해야 함", "note", "공통서류"),
             ("간이영수증 불인정, 이사, 중개보수 등 비용임을 확인할 수 있어야 함", "note", "유의사항")],
        )

    def test_documents_for_some_applicants_are_optional(self):
        documents, _ = to_details({"구비서류": (
            "○ 공통서류\n - 주민등록등본 1부\n - (카드결제인 경우) 카드영수증, 카드전표\n"
            "본인명의 통장 사용불가인 경우 추가 제출서류\n1. 제3자 명의 통장사본"
        )})
        self.assertEqual(
            [(d["title"], d.get("optional", False)) for d in documents],
            [("주민등록등본 1부", False), ("(카드결제인 경우) 카드영수증", True), ("카드전표", True),
             ("제3자 명의 통장사본", True)],
        )

    def test_bizinfo_attachments_become_forms_with_application_forms_first(self):
        documents, url = to_bizinfo_details({
            "fileNm": "참여제한 업종.hwpx@신청서식.hwpx",
            "flpthNm": "https://bizinfo.go.kr/f?sn=1@https://bizinfo.go.kr/f?sn=2",
            "printFileNm": "모집 공고.hwpx", "printFlpthNm": "https://bizinfo.go.kr/f?sn=0",
            "rceptEngnHmpgUrl": None,
        })
        self.assertEqual(
            [(d["title"], d["group"], d["url"][-4:]) for d in documents],
            [("신청서식.hwpx", "신청 서식", "sn=2"), ("참여제한 업종.hwpx", "참고 자료", "sn=1"),
             ("모집 공고.hwpx", "공고문", "sn=0")],
        )
        self.assertTrue(all(d["kind"] == "form" for d in documents))
        self.assertIsNone(url)
