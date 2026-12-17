import asyncio
import json
from unittest import TestCase

import httpx

from app.core.config import Settings
from app.features.auth.supabase import SupabaseAuthenticator
from app.main import create_app


USER = {"id": "10000000-0000-4000-8000-000000000001", "email": "team@example.com"}
LOGIN = {"email": "team@example.com", "password": "  test-password  "}
SESSION = {
    "access_token": "new-access",
    "refresh_token": "new-refresh",
    "token_type": "bearer",
    "expires_in": 3600,
    "user": USER,
}


class AuthRouteTests(TestCase):
    def request(self, handler, method, path, **kwargs):
        settings = Settings(
            _env_file=None,
            supabase_url="https://example.supabase.co",
            supabase_publishable_key="test-publishable",
        )

        async def send():
            with httpx.Client(transport=httpx.MockTransport(handler)) as upstream:
                app = create_app(settings=settings, supabase_auth=SupabaseAuthenticator(settings, upstream))
                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(transport=transport, base_url="http://test.local") as client:
                    return await client.request(method, path, **kwargs)

        return asyncio.run(send())

    def test_swagger_examples_are_valid_auth_requests(self):
        def handler(request):
            if request.url.path == "/auth/v1/signup":
                return httpx.Response(200, json=USER)
            self.assertEqual(request.url.path, "/auth/v1/token")
            return httpx.Response(200, json=SESSION)

        openapi = self.request(handler, "GET", "/openapi.json").json()
        for operation in ("login", "signup"):
            with self.subTest(operation=operation):
                path = f"/api/v1/auth/{operation}"
                body = openapi["paths"][path]["post"]["requestBody"]["content"]["application/json"]
                self.assertIn("examples", body)
                example = next(iter(body["examples"].values()))["value"]
                response = self.request(handler, "POST", path, json=example)
                self.assertEqual(response.status_code, 200)

    def test_login_delegates_password_grant_and_returns_only_session_fields(self):
        def handler(request):
            self.assertEqual(request.method, "POST")
            self.assertEqual(request.url.path, "/auth/v1/token")
            self.assertEqual(request.url.params["grant_type"], "password")
            self.assertEqual(request.headers["apikey"], "test-publishable")
            self.assertEqual(json.loads(request.content), LOGIN)
            return httpx.Response(200, json={
                "access_token": "access", "refresh_token": "refresh",
                "token_type": "bearer", "expires_in": 3600,
                "user": {**USER, "app_metadata": {"internal": True}},
            })

        response = self.request(handler, "POST", "/api/v1/auth/login", json=LOGIN)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(response.json(), {
            "access_token": "access", "refresh_token": "refresh", "token_type": "bearer",
            "expires_in": 3600, "user": {**USER, "display_name": None},
        })

    def test_profile_returns_verified_current_user(self):
        def handler(request):
            self.assertEqual(request.url.path, "/auth/v1/user")
            self.assertEqual(request.headers["authorization"], "Bearer access")
            return httpx.Response(200, json={
                **USER, "user_metadata": {"full_name": "테스트 사용자", "role": "admin"},
            })

        response = self.request(handler, "GET", "/api/v1/profile", headers={"Authorization": "Bearer access"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(response.json(), {**USER, "display_name": "테스트 사용자"})

    def test_missing_token_and_invalid_input_do_not_contact_supabase(self):
        def handler(_request):
            self.fail("Invalid requests must not contact Supabase")

        response = self.request(handler, "GET", "/api/v1/profile")
        self.assertEqual(response.status_code, 401)
        response = self.request(handler, "POST", "/api/v1/auth/login", json={"email": "bad", "password": "example"})
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("example", response.text)

    def test_login_errors_do_not_forward_upstream_message(self):
        for upstream_status, expected_status, code in (
            (400, 401, "INVALID_CREDENTIALS"),
            (429, 429, "AUTH_RATE_LIMITED"),
            (502, 503, "AUTH_UNAVAILABLE"),
        ):
            with self.subTest(status=upstream_status):
                def handler(_request):
                    return httpx.Response(upstream_status, json={"message": "private provider detail"})

                response = self.request(handler, "POST", "/api/v1/auth/login", json=LOGIN)
                self.assertEqual(response.status_code, expected_status)
                self.assertEqual(response.json()["error"]["code"], code)
                self.assertNotIn("private provider detail", response.text)

    def test_signup_handles_email_confirmation_and_immediate_session(self):
        for payload in ({**USER, "identities": []}, SESSION):
            with self.subTest(has_session="access_token" in payload):
                def handler(request):
                    self.assertEqual(request.url.path, "/auth/v1/signup")
                    self.assertEqual(json.loads(request.content), {**LOGIN, "data": {"full_name": "테스트"}})
                    return httpx.Response(200, json=payload)

                response = self.request(
                    handler, "POST", "/api/v1/auth/signup", json={**LOGIN, "display_name": " 테스트 "},
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers["cache-control"], "no-store")
                expected = (
                    {"status": "signed_in", "session": {**SESSION, "user": {**USER, "display_name": None}}}
                    if "access_token" in payload
                    else {"status": "confirmation_required", "session": None}
                )
                self.assertEqual(response.json(), expected)

    def test_signup_maps_provider_errors_to_safe_codes(self):
        for provider_code, upstream_status, status, code in (
            ("signup_disabled", 422, 403, "SIGNUP_DISABLED"),
            ("weak_password", 422, 422, "SIGNUP_REJECTED"),
            ("user_already_exists", 422, 422, "SIGNUP_REJECTED"),
            ("over_email_send_rate_limit", 429, 429, "AUTH_RATE_LIMITED"),
            ("unexpected_failure", 502, 503, "AUTH_UNAVAILABLE"),
        ):
            with self.subTest(provider_code=provider_code):
                def handler(_request):
                    return httpx.Response(upstream_status, json={"code": provider_code, "msg": "private detail"})

                response = self.request(handler, "POST", "/api/v1/auth/signup", json=LOGIN)
                self.assertEqual(response.status_code, status)
                self.assertEqual(response.json()["error"]["code"], code)
                self.assertNotIn("private detail", response.text)

    def test_refresh_rotates_session_and_rejects_invalid_token(self):
        for provider_status, payload in ((200, SESSION), (400, {"code": "refresh_token_not_found"})):
            with self.subTest(provider_status=provider_status):
                def handler(request):
                    self.assertEqual(request.url.path, "/auth/v1/token")
                    self.assertEqual(request.url.params["grant_type"], "refresh_token")
                    self.assertEqual(json.loads(request.content), {"refresh_token": "old-refresh"})
                    return httpx.Response(provider_status, json=payload)

                response = self.request(handler, "POST", "/api/v1/auth/refresh", json={"refresh_token": "old-refresh"})
                if provider_status == 200:
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.headers["cache-control"], "no-store")
                    self.assertEqual(response.json()["refresh_token"], "new-refresh")
                else:
                    self.assertEqual(response.status_code, 401)
                    self.assertEqual(response.json()["error"]["code"], "INVALID_REFRESH_TOKEN")

    def test_logout_revokes_current_session_only(self):
        for provider_status, expected in ((204, 204), (401, 401), (502, 503)):
            with self.subTest(provider_status=provider_status):
                def handler(request):
                    self.assertEqual(request.url.path, "/auth/v1/logout")
                    self.assertEqual(request.url.params["scope"], "local")
                    self.assertEqual(request.headers["authorization"], "Bearer access")
                    return httpx.Response(provider_status)

                response = self.request(
                    handler, "POST", "/api/v1/auth/logout", headers={"Authorization": "Bearer access"},
                )
                self.assertEqual(response.status_code, expected)
                if expected == 204:
                    self.assertEqual(response.content, b"")

        def unexpected_request(_request):
            self.fail("Missing access token must not contact Supabase")

        response = self.request(unexpected_request, "POST", "/api/v1/auth/logout")
        self.assertEqual(response.status_code, 401)
