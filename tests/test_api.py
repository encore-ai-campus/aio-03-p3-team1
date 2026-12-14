import asyncio
from contextlib import contextmanager
from datetime import datetime, timezone
from unittest import TestCase
from uuid import UUID

import httpx
from psycopg.errors import UndefinedTable

from app.core.config import Settings
from app.core.database import Database
from app.features.auth.supabase import SupabaseAuthenticator
from app.features.consultations.execution import ConsultationExecution
from app.features.consultations.schemas import ConsultationResponse, SourceResult
from app.main import create_app


OWNER = UUID("10000000-0000-4000-8000-000000000001")
OTHER = UUID("10000000-0000-4000-8000-000000000002")
NOW = datetime(2026, 12, 16, tzinfo=timezone.utc)
AUTH = {"Authorization": "Bearer owner"}


class MemoryRepository:
    def __init__(self):
        self.requests = {}
        self.saved_steps = []

    def start(self, request_id, user_id):
        self.requests[request_id] = {
            "user_id": user_id,
            "request_id": request_id,
            "status": "running",
            "started_at": NOW,
            "steps": [],
            "sources": [],
        }

    def save_step(self, request_id, step):
        self.saved_steps.append((request_id, step.node, step.status))
        self._store(request_id, step)

    def _store(self, request_id, step):
        # Same rule as the Postgres upsert: one step per node, and only a running step is replaced.
        steps = list(self.requests[request_id]["steps"])
        for index, saved in enumerate(steps):
            if saved.node == step.node:
                if saved.status == "running":
                    steps[index] = step
                break
        else:
            steps.append(step)
        self.requests[request_id]["steps"] = steps

    def fail(self, request_id, code, failure=None):
        self.requests[request_id].update(
            status="failed", finished_at=NOW, error_code=code
        )
        if failure is not None:
            for step in failure.steps:
                self._store(request_id, step)
            self.requests[request_id].update(sources=failure.sources)
        self.requests[request_id]["steps"] = [
            step.model_copy(update={"status": "failed", "finished_at": NOW, "error_code": code})
            if step.status == "running" else step
            for step in self.requests[request_id]["steps"]
        ]

    def finish(self, execution):
        result = execution.response
        for step in execution.steps:
            self._store(result.request_id, step)
        self.requests[result.request_id].update(
            status=result.status,
            finished_at=NOW,
            sources=result.sources,
        )

    def trace(self, request_id, user_id):
        found = self.requests.get(request_id)
        return found if found and found["user_id"] == user_id else None


class ReadyDatabase:
    def __init__(self, ready):
        self.available = ready

    def ready(self):
        return self.available


class TestApiClient:
    def __init__(self, app):
        self.app = app

    def request(self, method, path, **kwargs):
        async def send():
            transport = httpx.ASGITransport(app=self.app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test.local") as client:
                return await client.request(method, path, **kwargs)

        return asyncio.run(send())

    def get(self, path, **kwargs):
        return self.request("GET", path, **kwargs)

    def post(self, path, **kwargs):
        return self.request("POST", path, **kwargs)


class ApiTests(TestCase):
    def setUp(self):
        self.repository = MemoryRepository()

        def get_user(request):
            self.assertEqual(request.url.path, "/auth/v1/user")
            self.assertEqual(request.headers["apikey"], "test-key")
            token = request.headers["authorization"]
            if token not in ("Bearer owner", "Bearer other"):
                return httpx.Response(401)
            return httpx.Response(200, json={"id": str(OWNER if token.endswith("owner") else OTHER)})

        self.auth_client = httpx.Client(transport=httpx.MockTransport(get_user))
        self.addCleanup(self.auth_client.close)
        self.settings = Settings(
            _env_file=None, supabase_url="https://example.supabase.co", supabase_publishable_key="test-key"
        )

    def client(self, *, runner=None, ready=True):
        authenticator = SupabaseAuthenticator(self.settings, self.auth_client)
        return TestApiClient(create_app(
            settings=self.settings,
            database=ReadyDatabase(ready),
            authenticator=authenticator,
            repository=self.repository,
            runner=runner,
        ))

    def test_ready_requires_a_working_read(self):
        self.assertEqual(self.client().get("/health/ready").json(), {"status": "ready"})
        response = self.client(ready=False).get("/health/ready")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "not_ready"})

    def test_ready_rejects_database_with_only_initial_schema(self):
        class InitialSchemaDatabase(Database):
            @contextmanager
            def connection(self):
                yield self

            def execute(self, query):
                if "public.user_benefit_states" in query:
                    raise UndefinedTable("user state migration is missing")

        client = TestApiClient(create_app(settings=self.settings, database=InitialSchemaDatabase(self.settings)))
        self.assertEqual(client.get("/health/ready").status_code, 503)

    def test_app_starts_with_empty_optional_configuration(self):
        response = TestApiClient(create_app(settings=Settings(
            _env_file=None, database_url=None, supabase_url=None, supabase_publishable_key=None
        ))).get("/health/ready")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "not_ready"})

    def test_auth_rejects_missing_and_invalid_bearer_tokens(self):
        client = self.client()
        for headers in ({}, {"Authorization": "Bearer invalid"}):
            response = client.post("/api/v1/consultations", json={"question": "공고가 있나요?"}, headers=headers)
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.headers["www-authenticate"], "Bearer")
            self.assertEqual(response.json()["error"]["code"], "UNAUTHENTICATED")

    def test_validation_keeps_the_error_contract_and_does_not_echo_input(self):
        response = self.client().post(
            "/api/v1/consultations", json={"question": " ", "extra": "raw-secret"}, headers=AUTH
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"]["code"], "VALIDATION_ERROR")
        self.assertNotIn("raw-secret", response.text)

    def test_unconfigured_consultation_does_not_fabricate_results(self):
        client = self.client()
        response = client.post("/api/v1/consultations", json={"question": "지원이 있나요?"}, headers=AUTH)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["error"]["code"], "CONSULTATION_UNAVAILABLE")
        trace = client.get(f"/api/v1/consultations/{response.json()['request_id']}/trace", headers=AUTH)
        self.assertEqual(trace.status_code, 200)
        self.assertEqual(trace.json()["status"], "failed")
        self.assertNotIn("지원이 있나요", trace.text)

    def test_wired_consultation_uses_catalog_and_protects_condition_draft(self):
        from app.features.benefits.schemas import BenefitPage

        class EmptyCatalog:
            def search(self, *, source, **_params):
                return BenefitPage(items=[], total=0, page=1, page_size=6, sources=[
                    SourceResult(source=source, search_status="empty", candidate_count=0, freshness="latest_verified"),
                ])

        client = TestApiClient(create_app(
            settings=self.settings, authenticator=SupabaseAuthenticator(self.settings, self.auth_client),
            repository=self.repository, benefits=EmptyCatalog(),
        ))
        draft_path = "/api/v1/consultations/conditions/extract"
        self.assertEqual(client.post(draft_path, json={"question": "29살입니다."}).status_code, 401)
        draft = client.post(draft_path, json={"question": "29살입니다."}, headers=AUTH)
        self.assertEqual(draft.json()["suggested_conditions"]["personal"]["age_years"], 29)
        self.assertEqual(draft.headers["cache-control"], "no-store")

        response = client.post("/api/v1/consultations", json={"question": "지원이 있나요?"}, headers=AUTH)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["sources"][0]["search_status"], "empty")
        self.assertEqual(response.json()["answer_mode"], "template")

        preflight = client.request("OPTIONS", "/api/v1/me/conditions", headers={
            "Origin": "http://localhost:5173", "Access-Control-Request-Method": "PATCH",
        })
        self.assertEqual(preflight.status_code, 200)

    def test_workflow_response_is_saved_and_trace_is_private(self):
        def run(request_id, payload):
            self.assertEqual(payload.question, "공고가 있나요?")
            return ConsultationExecution(
                response=ConsultationResponse(
                    request_id=request_id,
                    status="partial",
                    answer="개인 혜택의 검색 결과가 없습니다. 사업자 자료는 확인할 수 없습니다.",
                    answer_mode="template",
                    sources=[
                        SourceResult(source="gov24", search_status="empty", candidate_count=0,
                                     freshness="latest_verified", dataset_version_id=OWNER, collected_at=NOW),
                        SourceResult(source="bizinfo", search_status="unavailable", candidate_count=0,
                                     freshness="unavailable", error_code="DATA_NOT_COLLECTED"),
                    ],
                    candidates=[],
                    missing_fields=[],
                ),
            )

        client = self.client(runner=run)
        response = client.post("/api/v1/consultations", json={"question": "  공고가 있나요?  "}, headers=AUTH)
        self.assertEqual(response.status_code, 201)
        result = response.json()
        self.assertEqual(result["status"], "partial")
        url = f"/api/v1/consultations/{result['request_id']}/trace"
        self.assertEqual(client.get(url, headers=AUTH).json()["sources"], result["sources"])
        denied = client.get(url, headers={"Authorization": "Bearer other"})
        self.assertEqual(denied.status_code, 404)
        self.assertEqual(denied.json()["error"]["code"], "CONSULTATION_NOT_FOUND")

    def test_steps_are_saved_while_the_graph_runs_without_duplicates(self):
        from app.features.consultations.workflow import LangGraphConsultationRunner
        from tests.test_consultation_workflow import Catalog

        client = self.client(runner=LangGraphConsultationRunner(Catalog()))
        response = client.post("/api/v1/consultations", headers=AUTH, json={"question": "관악구 구직자 지원"})
        self.assertEqual(response.status_code, 201)
        request_id = UUID(response.json()["request_id"])
        live = [(node, status) for saved_id, node, status in self.repository.saved_steps if saved_id == request_id]
        self.assertEqual(live[:6], [
            ("PLAN", "running"), ("PLAN", "succeeded"), ("PERSONAL", "running"), ("PERSONAL", "succeeded"),
            ("VERIFY", "running"), ("VERIFY", "succeeded"),
        ])
        trace = client.get(f"/api/v1/consultations/{request_id}/trace", headers=AUTH).json()
        self.assertEqual([step["node"] for step in trace["steps"]], ["PLAN", "PERSONAL", "VERIFY", "RESPONSE"])
        self.assertNotIn("running", [step["status"] for step in trace["steps"]])

    def test_unexpected_failure_midway_keeps_the_steps_so_far(self):
        from app.features.consultations.workflow import LangGraphConsultationRunner

        class BrokenCatalog:
            def search(self, **kwargs):
                raise RuntimeError("unexpected")

        client = self.client(runner=LangGraphConsultationRunner(BrokenCatalog()))
        response = client.post("/api/v1/consultations", headers=AUTH, json={"question": "관악구 구직자 지원"})
        self.assertEqual(response.status_code, 500)
        trace = client.get(f'/api/v1/consultations/{response.json()["request_id"]}/trace', headers=AUTH).json()
        self.assertEqual(trace["status"], "failed")
        self.assertEqual(
            [(step["node"], step["status"], step["error_code"]) for step in trace["steps"]],
            [("PLAN", "succeeded", None), ("PERSONAL", "failed", "INTERNAL_ERROR")],
        )

    def test_step_storage_failure_does_not_stop_the_consultation(self):
        from app.features.consultations.workflow import LangGraphConsultationRunner
        from tests.test_consultation_workflow import Catalog

        def unavailable(request_id, step):
            raise RuntimeError("storage down")

        self.repository.save_step = unavailable
        client = self.client(runner=LangGraphConsultationRunner(Catalog()))
        with self.assertLogs("app.features.consultations.workflow", level="WARNING"):
            response = client.post("/api/v1/consultations", headers=AUTH, json={"question": "관악구 구직자 지원"})
        self.assertEqual(response.status_code, 201)

    def test_exhausted_lookup_keeps_failed_steps_for_the_owner(self):
        from app.core.database import DatabaseUnavailable
        from app.features.consultations.workflow import LangGraphConsultationRunner

        class DownCatalog:
            def search(self, **kwargs):
                raise DatabaseUnavailable

        client = self.client(runner=LangGraphConsultationRunner(DownCatalog()))
        response = client.post("/api/v1/consultations", headers=AUTH, json={"question": "서울 서초구살고 27살이야"})
        self.assertEqual(response.status_code, 503)
        path = f'/api/v1/consultations/{response.json()["request_id"]}/trace'
        trace = client.get(path, headers=AUTH).json()
        self.assertEqual(trace["status"], "failed")
        self.assertEqual(trace["sources"][0]["search_status"], "unavailable")
        self.assertEqual([step["node"] for step in trace["steps"]], ["PLAN", "PERSONAL", "VERIFY"])
        lookup = trace["steps"][1]
        self.assertEqual(lookup["summary"]["attempt_count"], 2)
        self.assertEqual(lookup["summary"]["retry_error_code"], "DATABASE_UNAVAILABLE")
        self.assertFalse(lookup["summary"]["recovered"])
        self.assertEqual(trace["steps"][2]["status"], "failed")
        self.assertEqual(client.get(path, headers={"Authorization": "Bearer other"}).status_code, 404)
