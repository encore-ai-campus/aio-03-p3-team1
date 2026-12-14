import asyncio
from types import SimpleNamespace
from unittest import TestCase
from uuid import UUID

import httpx
from fastapi import FastAPI

from app.core.errors import register_error_handlers
from app.features.auth.supabase import unauthenticated
from app.features.consultations.schemas import ConfirmedConditions
from app.features.user_state.repository import merge_benefit_state, merge_conditions
from app.features.user_state.routes import router
from app.features.user_state.schemas import BenefitState


BENEFIT_ID = "gov24.Z292LXRlc3Q"
CONDITIONS_PATH = "/api/v1/me/conditions"
BENEFITS_PATH = "/api/v1/me/benefits"
BENEFIT_PATH = f"{BENEFITS_PATH}/{BENEFIT_ID}"
USER_IDS = {"first": UUID(int=1), "second": UUID(int=2)}


class UserStateTests(TestCase):
    def setUp(self):
        conditions = {}
        benefits = {}

        class MemoryUserState:
            def get_conditions(self, user_id):
                return conditions.get(user_id, ConfirmedConditions())

            def patch_conditions(self, user_id, patch):
                result = merge_conditions(self.get_conditions(user_id), patch)
                conditions[user_id] = result
                return result

            def list_benefits(self, user_id, *, saved, planned):
                return [
                    state for (owner, _), state in benefits.items()
                    if owner == user_id
                    and (state.saved or state.planned or state.document_checks)
                    and (saved is None or saved == state.saved)
                    and (planned is None or planned == state.planned)
                ]

            def patch_benefit(self, user_id, benefit_id, patch):
                key = (user_id, benefit_id)
                result = merge_benefit_state(benefits.get(key, BenefitState(benefit_id=benefit_id)), patch)
                benefits[key] = result
                return result

        def authenticate(token):
            if token not in USER_IDS:
                raise unauthenticated()
            return USER_IDS[token]

        self.catalog = {BENEFIT_ID: SimpleNamespace(documents=[SimpleNamespace(id="application")])}
        self.app = FastAPI()
        self.app.state.authenticator = authenticate
        self.app.state.user_state = MemoryUserState()
        self.app.state.benefits = SimpleNamespace(get=self.catalog.get)
        register_error_handlers(self.app)
        self.app.include_router(router)

    def request(self, method, path, token="first", **kwargs):
        async def send():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self.app), base_url="http://test.local"
            ) as client:
                headers = {"Authorization": f"Bearer {token}"} if token else {}
                return await client.request(method, path, headers=headers, **kwargs)

        return asyncio.run(send())

    def test_conditions_patch_keeps_unmentioned_values_and_clears_explicit_null(self):
        first = self.request("PATCH", CONDITIONS_PATH, json={
            "personal": {"age_years": 29, "income_band": "mid"},
            "business": {"industry": "food"},
        })
        self.assertEqual(first.status_code, 200)
        updated = self.request("PATCH", CONDITIONS_PATH, json={"personal": {"income_band": None}})
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["personal"]["age_years"], 29)
        self.assertIsNone(updated.json()["personal"]["income_band"])
        self.assertEqual(updated.json()["business"]["industry"], "food")
        self.assertEqual(self.request("GET", CONDITIONS_PATH, token="second").json(), {
            "personal": None, "business": None,
        })
        self.assertEqual(self.request("GET", CONDITIONS_PATH).headers["cache-control"], "no-store")

    def test_benefit_flags_and_document_checks_are_independent(self):
        checked = self.request("PATCH", BENEFIT_PATH, json={"document_checks": {"application": True}})
        self.assertEqual(checked.status_code, 200)
        self.assertEqual(checked.json(), {
            "benefit_id": BENEFIT_ID, "saved": False, "planned": False,
            "document_checks": {"application": True},
        })
        self.assertEqual(self.request("PATCH", BENEFIT_PATH, json={"saved": True}).status_code, 200)
        self.assertEqual(self.request("PATCH", BENEFIT_PATH, json={"planned": True}).status_code, 200)
        self.assertEqual(self.request("PATCH", BENEFIT_PATH, json={"saved": False}).status_code, 200)
        self.assertEqual(self.request("GET", BENEFITS_PATH, params={"saved": "true"}).json(), {"items": []})
        planned = self.request("GET", BENEFITS_PATH, params={"planned": "true"}).json()["items"]
        self.assertEqual(planned[0]["document_checks"], {"application": True})
        self.assertEqual(self.request("GET", BENEFITS_PATH, token="second").json(), {"items": []})

    def test_removed_notice_keeps_state_readable_and_can_be_cleared(self):
        self.assertEqual(self.request("PATCH", BENEFIT_PATH, json={"saved": True}).status_code, 200)
        self.catalog.clear()
        self.assertTrue(self.request("GET", BENEFITS_PATH).json()["items"][0]["saved"])
        self.assertEqual(self.request("PATCH", BENEFIT_PATH, json={"planned": True}).status_code, 404)
        self.assertEqual(self.request("PATCH", BENEFIT_PATH, json={"saved": False}).status_code, 200)
        self.assertEqual(self.request("GET", BENEFITS_PATH).json(), {"items": []})

    def test_rejects_unauthenticated_and_unknown_document_updates(self):
        self.assertEqual(self.request("GET", CONDITIONS_PATH, token=None).status_code, 401)
        self.assertEqual(self.request("PATCH", BENEFIT_PATH, token=None, json={"saved": True}).status_code, 401)
        missing_doc = self.request("PATCH", BENEFIT_PATH, json={"document_checks": {"other": True}})
        self.assertEqual(missing_doc.status_code, 422)
        self.assertEqual(missing_doc.json()["error"]["code"], "UNKNOWN_DOCUMENT")
        self.assertEqual(self.request("PATCH", BENEFIT_PATH, json={"saved": None}).status_code, 422)
