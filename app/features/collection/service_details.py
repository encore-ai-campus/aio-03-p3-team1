"""Fill notice.documents and notice.apply_url from the gov24 service detail API and bizinfo attachments.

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
from app.features.collection.sample_apis import BIZINFO_URL


SERVICE_DETAIL_URL = "https://api.odcloud.kr/api/gov24/v3/serviceDetail"
PER_PAGE = 1000
MAX_DOCUMENTS = 20
MAX_TITLE = 200
EMPTY = {"", "해당없음", "없음", "-", "해당 없음"}
DOCUMENT_FIELDS = (("구비서류", "submit"), ("본인확인필요구비서류", "consent"), ("공무원확인구비서류", "official"))

CURRENT_ROWS = "select source_id, documents, apply_url from public.notice where source = %s"
UPDATE_ROW = """
    update public.notice
       set documents = %s, apply_url = %s
     where source = %s and source_id = %s
"""

_GROUP = re.compile(r"^\s*[<〈《【\[]\s*(.+?)\s*[>〉》】\]]\s*$")
_TOP = re.compile(r"^\s*(?:[○●□■◆◇▶]|\d{1,2}(?:-\d{1,2})?[.)]|[①-⑳]|[가-하][.)])\s*")
_SUB = re.compile(r"^\s*[\-–—·•∙◦]\s*")
_NOTE = re.compile(r"^\s*[*※]\s*")
# 서류 이름에 흔히 들어가는 말. 쉼표로 나눌지, 짧은 줄이 서류인지 판단할 때 쓴다.
_DOCUMENT_WORD = re.compile(
    r"서$|서\(|서류|증|본|사본|자료|통장|영수증|전표|명세|사진|카드|대장|계약|확인|신분|여권|면허|진단|소견|내역|목록|양식|서식|계산서|약정|등록"
)
# 서류가 아니라 지켜야 할 내용을 말하는 문장의 끝
_NOTE_ENDING = re.compile(
    r"(?:함|한다|드립니다|습니다|해야\s*함|해야함|불인정|불가|금지|취소됨|적용|권장|있음|없음|바람|바랍니다|됩니다|합니다|한함|제외|미공개)\s*[.)]*$"
)
_NOTE_GROUP = re.compile(r"유의|주의|참고|안내|비고|기타")


# 모든 신청자가 아니라 해당되는 사람만 내는 서류: "(카드결제인 경우) …", "… (해당자)", "필요 시 …"
_OPTIONAL_TITLE = re.compile(
    r"^\(?[^)]{0,30}(?:경우|시\)|시에|해당|희망|원하는)|해당자|\(해당|해당\s*시|필요\s*시|경우에\s*한|희망\s*시|선택\s*\)"
)
_OPTIONAL_GROUP = re.compile(r"경우|추가|해당|희망|선택|필요\s*시")


def is_optional(title: str, group: str | None) -> bool:
    return bool(_OPTIONAL_TITLE.search(title) or (group and _OPTIONAL_GROUP.search(group)))


def _marker(line: str) -> str | None:
    if _NOTE.match(line):
        return "note"
    if _SUB.match(line):
        return "sub"
    if _TOP.match(line):
        return "top"
    return None


def _clean(line: str) -> str:
    for pattern in (_NOTE, _SUB, _TOP):
        line = pattern.sub("", line, count=1)
    return line.strip(" .;:")


def _split_commas(line: str) -> list[str]:
    """Split "신분증, 등본" into items only when every piece looks like a document name."""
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
    pieces = [part.strip(" .;:") for part in parts if part.strip(" .;:")]
    if len(pieces) > 1 and all(
        len(piece) <= 20 and piece.count(" ") <= 2 and _DOCUMENT_WORD.search(piece) for piece in pieces
    ):
        return pieces
    return [line]


def parse_documents(text: object, kind: str) -> list[dict]:
    """Turn the free text into checklist items.

    "○ 공통서류" followed by "- 등본" lines makes a group; "*"/"※" lines and the items under
    a "유의사항" group are notes, not documents; sentences that end like a rule ("~해야 함",
    "불인정") are notes too.
    """
    if not isinstance(text, str) or text.strip() in EMPTY:
        return []
    lines = [line for line in re.split(r"[\r\n]+", text) if line.strip()]
    items: list[tuple[str, str | None, str, bool]] = []
    group = None
    for index, raw in enumerate(lines):
        bracket = _GROUP.match(raw)
        if bracket:
            group = bracket.group(1)[:60]
            continue
        marker = _marker(raw)
        line = _clean(raw)
        if line in EMPTY:
            continue
        following = _marker(lines[index + 1]) if index + 1 < len(lines) else None
        # A top-level or plain line followed by "-" items is the name of those items.
        heading = (
            marker == "top" and following in ("sub", "note") and len(line) <= 30 and ":" not in line
        ) or (
            marker is None and following is not None
            and (len(line) <= 15 or re.search(r"(서류|사항|안내)$", line))
        )
        # "※ 유의사항"처럼 소제목만 있는 줄도 아래 줄들의 묶음 이름이다.
        if heading or (len(line) <= 10 and _NOTE_GROUP.search(line)):
            group = line[:60]
            continue
        if marker == "note" or (group and _NOTE_GROUP.search(group)) or _NOTE_ENDING.search(line):
            items.append((line, group, "note", False))
            continue
        # "(카드결제인 경우) 카드영수증, 카드전표" → 쉼표로 나눈 조각 모두 '해당되면'
        optional = is_optional(line, group)
        items.extend((piece, group, kind, optional) for piece in _split_commas(line))
    documents = []
    for title, group, item_kind, optional in dict.fromkeys(items):  # drop repeated lines, keep the order
        title = title[:MAX_TITLE]
        digest = hashlib.sha1(f"{item_kind}:{group}:{title}".encode()).hexdigest()[:10]
        document = {"id": f"{item_kind}-{digest}", "title": title, "kind": item_kind}
        if optional or (item_kind != "note" and is_optional(title, group)):
            document["optional"] = True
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


# ── 기업마당: 제출서류가 첨부 서식(hwp · pdf) 안에 있어서 서식 파일 자체를 내려받게 한다 ──
_FORM_NAME = re.compile(r"신청|서식|양식|제출|동의서|계획서|확인서|서약서|첨부")


def to_bizinfo_details(row: dict) -> tuple[list[dict], str | None]:
    """Attachments of a bizinfo notice as downloadable items (kind=form), application forms first."""
    names = str(row.get("fileNm") or "").split("@")
    urls = str(row.get("flpthNm") or "").split("@")
    files = [
        (name.strip(), url.strip()) for name, url in zip(names, urls)
        if name.strip() and url.strip().startswith(("http://", "https://"))
    ]
    notice_name, notice_url = str(row.get("printFileNm") or "").strip(), str(row.get("printFlpthNm") or "").strip()
    documents = []
    for name, url in sorted(files, key=lambda file: not _FORM_NAME.search(file[0])):
        group = "신청 서식" if _FORM_NAME.search(name) else "참고 자료"
        digest = hashlib.sha1(f"form:{name}".encode()).hexdigest()[:10]
        documents.append({"id": f"form-{digest}", "title": name[:MAX_TITLE], "kind": "form", "group": group, "url": url})
    if notice_name and notice_url.startswith(("http://", "https://")):
        digest = hashlib.sha1(f"form:{notice_name}".encode()).hexdigest()[:10]
        documents.append({"id": f"form-{digest}", "title": notice_name[:MAX_TITLE], "kind": "form",
                          "group": "공고문", "url": notice_url})
    url = str(row.get("rceptEngnHmpgUrl") or "").strip()
    return documents[:MAX_DOCUMENTS], url if url.startswith(("http://", "https://")) else None


def _bizinfo_rows(payload: object) -> list[dict]:
    if isinstance(payload, list) and (not payload or isinstance(payload[0], dict)):
        return payload
    if isinstance(payload, dict):
        for value in payload.values():
            rows = _bizinfo_rows(value)
            if rows:
                return rows
    return []


def fetch_bizinfo_details(key: str, client: httpx.Client) -> dict[str, tuple[list[dict], str | None]]:
    details: dict[str, tuple[list[dict], str | None]] = {}
    page = 1
    while True:
        response = client.get(BIZINFO_URL, params={
            "pageNo": page, "numOfRows": PER_PAGE, "dataType": "json", "serviceKey": key,
        })
        response.raise_for_status()
        rows = _bizinfo_rows(response.json())
        for row in rows:
            if isinstance(row.get("pblancId"), str):
                details[row["pblancId"]] = to_bizinfo_details(row)
        if len(rows) < PER_PAGE:
            return details
        page += 1


def _apply(connection, source: str, details: dict, limit: int | None, dry_run: bool) -> None:
    rows = connection.execute(CURRENT_ROWS, (source,)).fetchall()
    targets = [
        (row["source_id"], *details[row["source_id"]]) for row in rows
        if row["source_id"] in details
        and (row["documents"] or [], row["apply_url"]) != details[row["source_id"]]
    ]
    if limit is not None:
        targets = targets[:limit]
    print(f"{source} 공고 {len(rows)}건 중 바뀔 공고 {len(targets)}건")
    if dry_run or not targets:
        for source_id, documents, url in targets[:3]:
            print(f"  {source_id}: 항목 {len(documents)}개 {[d['title'][:30] for d in documents[:3]]} · {url}")
        return
    with connection.transaction(), connection.cursor() as cursor:
        cursor.executemany(UPDATE_ROW, [(Jsonb(documents), url, source, source_id) for source_id, documents, url in targets])
    print(f"{source}: 서류 · 신청 주소를 채운 공고 {len(targets)}건")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="정부24 구비서류 · 기업마당 첨부 서식과 신청 주소를 notice에 채웁니다.")
    parser.add_argument("--source", choices=["gov24", "bizinfo", "all"], default="all", help="채울 출처 (기본 all)")
    parser.add_argument("--limit", type=int, help="출처마다 이번에 처리할 최대 공고 수")
    parser.add_argument("--dry-run", action="store_true", help="DB를 바꾸지 않고 바뀔 건수와 예시만 보여 줍니다.")
    args = parser.parse_args(argv)

    settings = Settings()
    if not settings.database_url:
        print(".env에 DATABASE_URL이 필요합니다.", file=sys.stderr)
        return 1
    jobs = []
    with httpx.Client(timeout=90, headers={"Accept": "application/json"}) as client:
        if args.source in ("gov24", "all"):
            if not settings.gov24_service_key:
                print(".env에 GOV24_SERVICE_KEY가 필요합니다.", file=sys.stderr)
                return 1
            details = fetch_details(unquote(settings.gov24_service_key.get_secret_value().strip()), client)
            print(f"정부24 상세: 서비스 {len(details)}건 · 구비서류 {sum(1 for d, _ in details.values() if d)}건"
                  f" · 신청 주소 {sum(1 for _, u in details.values() if u)}건")
            jobs.append(("gov24", details))
        if args.source in ("bizinfo", "all"):
            if not settings.bizinfo_service_key:
                print(".env에 BIZINFO_SERVICE_KEY가 필요합니다.", file=sys.stderr)
                return 1
            details = fetch_bizinfo_details(unquote(settings.bizinfo_service_key.get_secret_value().strip()), client)
            print(f"기업마당: 공고 {len(details)}건 · 첨부 서식 {sum(1 for d, _ in details.values() if d)}건"
                  f" · 접수 사이트 {sum(1 for _, u in details.values() if u)}건")
            jobs.append(("bizinfo", details))

    with psycopg.connect(settings.database_url.get_secret_value(), row_factory=dict_row) as connection:
        for source, details in jobs:
            _apply(connection, source, details, args.limit, args.dry_run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
