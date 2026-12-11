from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import patch

import httpx

from app.core.config import Settings
from app.features.collection.sample_apis import main


class PublicDataSampleTests(TestCase):
    def run_sample(self, arguments, handler, **settings):
        out, err = StringIO(), StringIO()
        config = Settings(_env_file=None, gov24_service_key=None, bizinfo_service_key=None)
        config = Settings.model_validate({**config.model_dump(), **settings})
        client = httpx.Client(transport=httpx.MockTransport(handler))
        self.addCleanup(client.close)
        with (
            patch("app.features.collection.sample_apis.Settings", return_value=config),
            patch("app.features.collection.sample_apis.httpx.Client", return_value=client),
            redirect_stdout(out),
            redirect_stderr(err),
        ):
            code = main(arguments)
        return code, out.getvalue(), err.getvalue()

    def test_gov24_requests_one_page_with_a_key_encoded_once(self):
        seen = []

        def handler(request):
            seen.append(request)
            self.assertEqual(request.url.host, "api.odcloud.kr")
            self.assertEqual(request.url.path, "/api/gov24/v3/serviceList")
            self.assertEqual(dict(request.url.params), {
                "page": "1", "perPage": "2", "returnType": "JSON", "serviceKey": "sample+gov=",
            })
            return httpx.Response(200, json={"totalCount": 400, "data": [{"서비스ID": "1", "서비스명": "샘플"}]})

        code, output, errors = self.run_sample(["gov24"], handler, gov24_service_key="sample%2Bgov%3D")
        self.assertEqual((code, len(seen), errors), (0, 1, ""))
        self.assertIn("서비스명", output)
        self.assertIn("totalCount", output)

    def test_bizinfo_receives_its_own_key_and_uses_the_published_operation(self):
        def handler(request):
            self.assertEqual(request.url.host, "apis.data.go.kr")
            self.assertEqual(request.url.path, "/1421000/bizinfo/pblancBsnsService")
            self.assertEqual(dict(request.url.params), {
                "serviceKey": "sample-biz", "pageNo": "1", "numOfRows": "3", "dataType": "json",
            })
            return httpx.Response(200, json={"response": {"header": {"resultCode": "00"}, "body": {"items": [{"pblancNm": "공고 예시"}]}}})

        code, output, errors = self.run_sample(["bizinfo", "--limit", "3"], handler, bizinfo_service_key="sample-biz")
        self.assertEqual((code, errors), (0, ""))
        self.assertIn("공고 예시", output)

    def test_missing_key_does_not_call_provider(self):
        def handler(_request):
            self.fail("missing key should prevent an external request")

        code, output, errors = self.run_sample(["bizinfo"], handler)
        self.assertEqual((code, output), (1, ""))
        self.assertIn("BIZINFO_SERVICE_KEY", errors)

    def test_all_continues_after_an_xml_gateway_error_without_exposing_keys(self):
        def handler(request):
            if request.url.host == "api.odcloud.kr":
                return httpx.Response(
                    200,
                    text="<OpenAPI_ServiceResponse><cmmMsgHeader>"
                    "<returnReasonCode>30</returnReasonCode><errMsg>gov-private</errMsg>"
                    "</cmmMsgHeader></OpenAPI_ServiceResponse>",
                )
            return httpx.Response(200, json={"items": [{"title": "사업자 공고", "debug": "biz+private="}]})

        code, output, errors = self.run_sample(
            ["all"], handler, gov24_service_key="gov-private", bizinfo_service_key="biz+private=",
        )
        self.assertEqual(code, 1)
        self.assertIn("30", errors)
        self.assertIn("사업자 공고", output)
        for secret in ("gov-private", "biz+private=", "biz%2Bprivate%3D"):
            self.assertNotIn(secret, output + errors)
