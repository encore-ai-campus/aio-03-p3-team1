"""Page fetching for the public-data APIs, shared by collection runs."""

from dataclasses import dataclass
from typing import Literal
from urllib.parse import unquote

import httpx

from app.features.collection.sample_apis import BIZINFO_URL, GOV24_URL, SampleError, _decode_response


Source = Literal["gov24", "bizinfo"]


class FetchError(Exception):
    """A page could not be read. `code` is stored in collection_attempts.error_code."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass
class Page:
    items: list[dict]
    total_count: int | None


def _request_params(source: Source, page: int, per_page: int, key: str) -> tuple[str, dict]:
    # Accept a portal-provided encoded key without HTTPX encoding it twice.
    service_key = unquote(key.strip())
    if source == "gov24":
        return GOV24_URL, {"page": page, "perPage": per_page, "returnType": "JSON", "serviceKey": service_key}
    return BIZINFO_URL, {"pageNo": page, "numOfRows": per_page, "dataType": "json", "serviceKey": service_key}


def _as_int(value: object) -> int | None:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _find_items(payload: object) -> tuple[list, int | None]:
    """Return the item list from either the odcloud or the data.go.kr envelope."""
    if isinstance(payload, list):
        return payload, None
    if not isinstance(payload, dict):
        return [], None
    if isinstance(payload.get("data"), list):  # odcloud (gov24)
        return payload["data"], _as_int(payload.get("totalCount"))

    envelope = payload.get("response") if isinstance(payload.get("response"), dict) else payload
    body = envelope.get("body") if isinstance(envelope.get("body"), dict) else envelope
    total = _as_int(body.get("totalCount"))
    items = body.get("items")
    if isinstance(items, dict):
        items = items.get("item")
    if isinstance(items, dict):
        items = [items]
    if isinstance(items, list):
        return items, total
    for key in ("jsonArray", "item", "data"):
        if isinstance(body.get(key), list):
            return body[key], total
    if items in (None, "") and total == 0:
        return [], 0
    raise FetchError("RESPONSE_FORMAT_CHANGED")


def fetch_page(client: httpx.Client, source: Source, page: int, per_page: int, key: str) -> Page:
    url, params = _request_params(source, page, per_page, key)
    try:
        response = client.get(url, params=params)
    except httpx.TimeoutException:
        raise FetchError("SOURCE_TIMEOUT") from None
    except httpx.RequestError:
        raise FetchError("SOURCE_CONNECTION_FAILED") from None
    try:
        payload = _decode_response(response)
    except SampleError:
        raise FetchError("SOURCE_API_ERROR") from None
    items, total = _find_items(payload)
    return Page(items=[item for item in items if isinstance(item, dict)], total_count=total)
