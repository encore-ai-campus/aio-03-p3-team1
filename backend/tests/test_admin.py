import asyncio
from unittest import TestCase
from uuid import UUID

import httpx
from fastapi import FastAPI

from app.core.errors import register_error_handlers
from app.features.admin.routes import router
from app.features.auth.supabase import unauthenticated


ADMIN = UUID(int=1)
MEMBER = UUID(int=2)
RUN_ID = UUID(int=3)
STARTED = "2026-12-14T00:00:00Z"
FINISHED = "2026-12-14T00:01:00Z"


class AdminRoutesTests(TestCase):
    def setUp(self):
        class AdminRepository:
            def overview(self):
                return {"collection_counts": {"failed": 1}, "consultation_counts": {"completed": 2}, "sources": []}

            def list_runs(self, *, kind, status, page, page_size):
                if (kind, status, page, page_size) != ("collection", "failed", 2, 1):
                    raise ValueError("Unexpected filters")
                return {
                    "items": [{"run_id": RUN_ID, "kind": kind, "status": status,
                               "started_at": STARTED, "finished_at": FINISHED,
                               "error_codes": ["SOURCE_REQUEST_FAILED"]}],
                    "total": 2, "page": page, "page_size": page_size,
                }

            def get_run(self, run_id):
                if run_id != RUN_ID:
                    return None
                return {
                    "run_id": run_id, "kind": "consultation", "status": "failed",
                    "started_at": STARTED, "finished_at": FINISHED, "error_codes": ["INTERNAL_ERROR"],
                    "steps": [{"stage": "PLAN", "status": "failed", "started_at": STARTED,
                               "finished_at": FINISHED, "error_code": "INTERNAL_ERROR",
                               "summary": {"email": "private@example.com"}}],
                    "user_id": MEMBER,
                }

            def system(self):
                return {"database_status": "unavailable", "sources": []}

        def authenticate(token):
            if token == "admin":
                return ADMIN
            if token == "member":
                return MEMBER
            raise unauthenticated()

        self.app = FastAPI()
        self.app.state.authenticator = authenticate
        self.app.state.admin_user_ids = {ADMIN}
        self.app.state.admin = AdminRepository()
        register_error_handlers(self.app)
        self.app.include_router(router)

    def request(self, path, token="admin", **kwargs):
        async def send():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self.app), base_url="http://test.local"
            ) as client:
                headers = {"Authorization": f"Bearer {token}"} if token else {}
                return await client.get(f"/api/v1/admin{path}", headers=headers, **kwargs)

        return asyncio.run(send())

    def test_admin_access_requires_verified_uid_in_server_allowlist(self):
        self.assertEqual(self.request("/overview", token=None).status_code, 401)
        rejected = self.request("/overview", token="member")
        self.assertEqual(rejected.status_code, 403)
        self.assertEqual(rejected.json()["error"]["code"], "ADMIN_REQUIRED")
        allowed = self.request("/overview")
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(allowed.json()["collection_counts"]["failed"], 1)
        self.assertEqual(allowed.headers["cache-control"], "no-store")
        self.app.state.admin_user_ids = set()
        self.assertEqual(self.request("/overview").status_code, 403)

    def test_runs_enforces_pagination_bounds_and_supports_filters(self):
        response = self.request("/runs", params={"kind": "collection", "status": "failed", "page": 2, "page_size": 1})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total"], 2)
        self.assertEqual(response.json()["items"][0]["error_codes"], ["SOURCE_REQUEST_FAILED"])
        self.assertEqual(self.request("/runs", params={"page_size": 101}).status_code, 422)

    def test_run_details_do_not_expose_user_identifiers_or_trace_payloads(self):
        response = self.request(f"/runs/{RUN_ID}")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("user_id", response.json())
        self.assertNotIn("summary", response.json()["steps"][0])
        self.assertEqual(response.json()["steps"][0]["stage"], "PLAN")
        self.assertEqual(self.request(f"/runs/{UUID(int=4)}").status_code, 404)

    def test_system_remains_readable_when_database_is_unavailable(self):
        response = self.request("/system")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"database_status": "unavailable", "sources": []})
