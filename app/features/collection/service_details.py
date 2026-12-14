"""Fill notice.documents and notice.apply_url from the gov24 service detail API.

The detail API (serviceDetail) has the required documents as free text ("구비서류") and the
online application URL ("온라인신청사이트URL"). Each document line becomes one checklist item.
Documents an official checks ("공무원확인구비서류") or that need the applicant's consent
("본인확인필요구비서류") are kept with their own kind, so the screen can say they need no paper.
Rows are only overwritten when the value changed, so the script can be run again.

    uv run --locked python -X utf8 -m app.features.collection.service_details --dry-run
    uv run --locked python -X utf8 -m app.features.collection.service_details --limit 50
"""

import argparse
import hashlib
import re
import sys
from urllib.parse import unquote

import httpx
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.core.config import Settings


SERVICE_DETAIL_URL = "https://api.odcloud.kr/api/gov24/v3/serviceDetail"
PER_PAGE = 1000
MAX_DOCUMENTS = 20
MAX_TITLE = 200
EMPTY = {"", "해당없음", "없음", "-", "해당 없음"}
DOCUMENT_FIELDS = (("구비서류", "submit"), ("본인확인필요구비서류", "consent"), ("공무원확인구비서류", "official"))

CURRENT_ROWS = "select source_id, documents, apply_url from public.notice where source = 'gov24'"
UPDATE_ROW = """
    update public.notice
       set documents = %s, apply_url = %s
     where source = 'gov24' and source_id = %s
"""

_GROUP = re.compile(r"^\s*[<〈《【\[]\s*(.+?)\s*[>〉》】\]]\s*$")
_BULLET = re.compile(r"^\s*(?:[○●◦•·∙\-–—*※]|\d{1,2}(?:-\d{1,2})?[.)]|[①-⑳]|[가-하][.)])\s*")


def _split_commas(line: str) -> list[str]:
    """Split "신분증, 등본" into two items, but not commas inside parentheses."""
    parts, depth, current = [], 0, ""
    for char in line:
        if char in "([":
            depth += 1
        elif char in ")]":
            depth -= 1
        if char == "," and depth <= 0:
            parts.append(current)
            current = ""
        else:
            current += char
    parts.append(current)
    return parts


def parse_documents(text: object, kind: str) -> list[dict]:
    if not isinstance(text, str) or text.strip() in EMPTY:
        return []
    items: list[tuple[str, str | None]] = []
    group = None
    for line in re.split(r"[\r\n]+", text):
        # "<사업주 융자>" 같은 줄은 서류가 아니라 아래 서류들의 묶음 이름이다.
        heading = _GROUP.match(line)
        if heading:
            group = heading.group(1)[:60]
            continue
        line = _BULLET.sub("", line).strip()
        if line in EMPTY:
            continue
        # A short comma list is several documents; a long sentence stays one item.
        pieces = _split_commas(line) if len(line) <= 80 and "경우" not in line else [line]
        items.extend((piece.strip(" .;:"), group) for piece in pieces if piece.strip(" .;:") not in EMPTY)
    documents = []
    for title, group in dict.fromkeys(items):  # drop repeated lines, keep the order
        title = title[:MAX_TITLE]
        digest = hashlib.sha1(f"{kind}:{group}:{title}".encode()).hexdigest()[:10]
        document = {"id": f"{kind}-{digest}", "title": title, "kind": kind}
        if group:
            document["group"] = group
        documents.append(document)
    return documents


def to_details(row: dict) -> tuple[list[dict], str | None]:
    documents: list[dict] = []
    for field, kind in DOCUMENT_FIELDS:
        documents.extend(parse_documents(row.get(field), kind))
    url = row.get("온라인신청사이트URL")
    url = url.strip() if isinstance(url, str) else ""
    return documents[:MAX_DOCUMENTS], url if url.startswith(("http://", "https://")) else None


def fetch_details(key: str, client: httpx.Client) -> dict[str, tuple[list[dict], str | None]]:
    details: dict[str, tuple[list[dict], str | None]] = {}
    page, seen = 1, 0
    while True:
        response = client.get(SERVICE_DETAIL_URL, params={
            "page": page, "perPage": PER_PAGE, "returnType": "JSON", "serviceKey": key,
        })
        response.raise_for_status()
        payload = response.json()
        rows = payload.get("data") or []
        for row in rows:
            if isinstance(row.get("서비스ID"), str):
                details[row["서비스ID"]] = to_details(row)
        seen += len(rows)
        if not rows or seen >= int(payload.get("totalCount") or 0):
            return details
        page += 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="정부24 상세의 구비서류와 신청 주소를 notice에 채웁니다.")
    parser.add_argument("--limit", type=int, help="이번에 처리할 최대 공고 수")
    parser.add_argument("--dry-run", action="store_true", help="DB를 바꾸지 않고 바뀔 건수와 예시만 보여 줍니다.")
    args = parser.parse_args(argv)

    settings = Settings()
    if not settings.gov24_service_key or not settings.database_url:
        print(".env에 GOV24_SERVICE_KEY와 DATABASE_URL이 필요합니다.", file=sys.stderr)
        return 1
    key = unquote(settings.gov24_service_key.get_secret_value().strip())
    with httpx.Client(timeout=60, headers={"Accept": "application/json"}) as client:
        details = fetch_details(key, client)
    with_documents = sum(1 for documents, _ in details.values() if documents)
    with_url = sum(1 for _, url in details.values() if url)
    print(f"상세 API: 서비스 {len(details)}건 · 구비서류 {with_documents}건 · 신청 주소 {with_url}건")

    with psycopg.connect(settings.database_url.get_secret_value(), row_factory=dict_row) as connection:
        rows = connection.execute(CURRENT_ROWS).fetchall()
        targets = [
            (row["source_id"], *details[row["source_id"]]) for row in rows
            if row["source_id"] in details
            and (row["documents"] or [], row["apply_url"]) != details[row["source_id"]]
        ]
        if args.limit is not None:
            targets = targets[:args.limit]
        print(f"정부24 공고 {len(rows)}건 중 바뀔 공고 {len(targets)}건")
        if args.dry_run or not targets:
            for source_id, documents, url in targets[:3]:
                print(f"  {source_id}: 서류 {len(documents)}개 {[d['title'][:30] for d in documents[:3]]} · {url}")
            return 0
        with connection.transaction(), connection.cursor() as cursor:
            cursor.executemany(UPDATE_ROW, [(Jsonb(documents), url, source_id) for source_id, documents, url in targets])
        print(f"구비서류 · 신청 주소를 채운 공고 {len(targets)}건")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
