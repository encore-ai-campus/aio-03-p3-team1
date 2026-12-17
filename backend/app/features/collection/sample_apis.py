"""Fetch one sample page from each configured public-data API."""

import argparse
import json
import re
import sys
from urllib.parse import quote, unquote
from xml.etree import ElementTree

import httpx
from pydantic import ValidationError

from app.core.config import Settings


GOV24_URL = "https://api.odcloud.kr/api/gov24/v3/serviceList"
BIZINFO_URL = "https://apis.data.go.kr/1421000/bizinfo/pblancBsnsService"
SUCCESS_CODES = {"0", "00", "000", "0000", "NORMAL_SERVICE", "SUCCESS"}


class SampleError(Exception):
    pass


def _check_result_code(code: object) -> None:
    if code is None:
        return
    value = str(code).strip()
    if value in SUCCESS_CODES:
        return
    detail = f" (코드 {value})" if re.fullmatch(r"-?[0-9]{1,5}", value) else ""
    raise SampleError(f"기관에서 API 오류를 반환했습니다{detail}. 인증키와 활용 권한을 확인하세요.")


def _check_json_error(payload: object) -> None:
    if not isinstance(payload, dict):
        return
    closed_response = payload.get("OpenAPI_ServiceResponse")
    if isinstance(closed_response, dict):
        header = closed_response.get("cmmMsgHeader")
        if isinstance(header, dict):
            _check_result_code(header.get("returnReasonCode"))
        raise SampleError("공공데이터 게이트웨이가 오류를 반환했습니다.")

    envelope = payload.get("response")
    response = envelope if isinstance(envelope, dict) else payload
    header = response.get("header")
    if isinstance(header, dict):
        _check_result_code(header.get("resultCode"))
    _check_result_code(response.get("resultCode"))
    if "msg" in payload:
        _check_result_code(payload.get("code"))


def _decode_response(response: httpx.Response) -> object:
    try:
        payload = response.json()
    except ValueError:
        # The gateway sometimes returns an XML error despite requesting JSON.
        try:
            root = ElementTree.fromstring(response.content[:16384])
        except ElementTree.ParseError:
            root = None
        if root is not None:
            for element in root.iter():
                if element.tag.rsplit("}", 1)[-1] in {"returnReasonCode", "resultCode"}:
                    _check_result_code(element.text)
        if response.is_error or response.is_redirect:
            raise SampleError(f"기관이 HTTP {response.status_code} 응답을 반환했습니다.") from None
        raise SampleError("기관 응답이 JSON 형식이 아닙니다.") from None

    _check_json_error(payload)
    if response.is_error or response.is_redirect:
        raise SampleError(f"기관이 HTTP {response.status_code} 응답을 반환했습니다.")
    if not isinstance(payload, (dict, list)):
        raise SampleError("JSON 응답에 조회 결과가 없습니다.")
    return payload


def _sample_setup(source: str, limit: int, config: Settings) -> tuple[str, dict, str]:
    if source == "gov24":
        url = GOV24_URL
        params = {"page": 1, "perPage": limit, "returnType": "JSON"}
        key_name, setting = "GOV24_SERVICE_KEY", config.gov24_service_key
    else:
        url = BIZINFO_URL
        params = {"pageNo": 1, "numOfRows": limit, "dataType": "json"}
        key_name, setting = "BIZINFO_SERVICE_KEY", config.bizinfo_service_key

    entered_key = setting.get_secret_value().strip() if setting else ""
    if not entered_key:
        raise SampleError(f".env에 {key_name} 값이 없습니다.")

    # Accept a portal-provided encoded key without HTTPX encoding it twice.
    params["serviceKey"] = unquote(entered_key)
    return url, params, entered_key


def _show_sample(client: httpx.Client, source: str, limit: int, config: Settings) -> None:
    url, params, entered_key = _sample_setup(source, limit, config)
    try:
        response = client.get(url, params=params)
    except httpx.TimeoutException:
        raise SampleError("API 응답 시간이 초과됐습니다.") from None
    except httpx.RequestError:
        raise SampleError("API 연결에 실패했습니다. 네트워크를 확인하세요.") from None

    payload = _decode_response(response)
    preview = json.dumps(payload, ensure_ascii=False, indent=2)
    for secret in {entered_key, params["serviceKey"], quote(params["serviceKey"], safe="")}:
        preview = preview.replace(json.dumps(secret, ensure_ascii=False)[1:-1], "[REDACTED]")
    print(f"[{source}] 첫 페이지, 요청 건수 {limit}")
    print(preview)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="공공데이터 API의 첫 페이지 JSON을 확인합니다.")
    parser.add_argument("source", choices=["gov24", "bizinfo", "all"])
    parser.add_argument("--limit", type=int, default=2, metavar="1-10", help="출처별 요청 건수 (기본 2)")
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 10:
        parser.error("--limit은 1~10 사이여야 합니다.")

    try:
        config = Settings()
    except ValidationError:
        print(".env 설정 형식을 확인하세요.", file=sys.stderr)
        return 1

    sources = ["gov24", "bizinfo"] if args.source == "all" else [args.source]
    exit_code = 0
    with httpx.Client(timeout=15, headers={"Accept": "application/json"}, follow_redirects=False) as client:
        for source in sources:
            try:
                _show_sample(client, source, args.limit, config)
            except SampleError as error:
                print(f"[{source}] {error}", file=sys.stderr)
                exit_code = 1
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
