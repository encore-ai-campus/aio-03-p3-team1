"""Add the gov24 support-condition age range to notice.conditions.

notice.conditions already holds the support-condition codes flagged "Y" (JA0101, JA0327, ...).
The age range (JA0110, JA0111) is a number in the API, so it is appended as "JA0110=<min>" and
"JA0111=<max>". Existing codes are never changed or removed; rows that already have an age code
are skipped, so the script can be run again.

    uv run --locked python -X utf8 -m app.features.collection.support_conditions --dry-run
    uv run --locked python -X utf8 -m app.features.collection.support_conditions --limit 50 --backup backup.jsonl
"""

import argparse
import json
import sys
from urllib.parse import unquote

import httpx
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.core.config import Settings
from app.features.benefits.matching import AGE_MAX_CODE, AGE_MIN_CODE


SUPPORT_CONDITIONS_URL = "https://api.odcloud.kr/api/gov24/v3/supportConditions"
PER_PAGE = 1000

PENDING_ROWS = """
    select source_id, conditions
      from public.notice
     where source = 'gov24'
       and jsonb_typeof(conditions) = 'array'
       and not exists (
           select 1 from jsonb_array_elements_text(conditions) as code(value)
            where starts_with(code.value, 'JA0110=') or starts_with(code.value, 'JA0111=')
       )
     order by source_id
"""

APPEND_AGE = """
    update public.notice
       set conditions = conditions || %s
     where source = 'gov24' and source_id = %s
       and jsonb_typeof(conditions) = 'array'
       and not exists (
           select 1 from jsonb_array_elements_text(conditions) as code(value)
            where starts_with(code.value, 'JA0110=') or starts_with(code.value, 'JA0111=')
       )
"""


def fetch_age_ranges(key: str, client: httpx.Client) -> dict[str, tuple[int, int]]:
    ages: dict[str, tuple[int, int]] = {}
    page, seen = 1, 0
    while True:
        response = client.get(SUPPORT_CONDITIONS_URL, params={
            "page": page, "perPage": PER_PAGE, "returnType": "JSON", "serviceKey": key,
        })
        response.raise_for_status()
        payload = response.json()
        rows = payload.get("data") or []
        for row in rows:
            low, high = row.get(AGE_MIN_CODE), row.get(AGE_MAX_CODE)
            if isinstance(row.get("서비스ID"), str) and type(low) is int and type(high) is int:
                ages[row["서비스ID"]] = (low, high)
        seen += len(rows)
        if not rows or seen >= int(payload.get("totalCount") or 0):
            return ages
        page += 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="정부24 지원조건의 나이 범위를 notice.conditions에 덧붙입니다.")
    parser.add_argument("--limit", type=int, help="이번에 처리할 최대 공고 수")
    parser.add_argument("--dry-run", action="store_true", help="DB를 바꾸지 않고 바뀔 건수만 보여 줍니다.")
    parser.add_argument("--backup", help="바꾸기 전 conditions 값을 JSON Lines로 저장할 파일")
    args = parser.parse_args(argv)

    settings = Settings()
    if not settings.gov24_service_key or not settings.database_url:
        print(".env에 GOV24_SERVICE_KEY와 DATABASE_URL이 필요합니다.", file=sys.stderr)
        return 1
    key = unquote(settings.gov24_service_key.get_secret_value().strip())
    with httpx.Client(timeout=60, headers={"Accept": "application/json"}) as client:
        ages = fetch_age_ranges(key, client)
    print(f"지원조건 API: 나이 범위가 있는 서비스 {len(ages)}건")

    with psycopg.connect(settings.database_url.get_secret_value(), row_factory=dict_row) as connection:
        pending = connection.execute(PENDING_ROWS).fetchall()
        targets = [row for row in pending if row["source_id"] in ages]
        if args.limit is not None:
            targets = targets[:args.limit]
        print(f"나이 코드가 없는 정부24 공고 {len(pending)}건 중 이번 대상 {len(targets)}건")
        if args.dry_run or not targets:
            for row in targets[:5]:
                low, high = ages[row["source_id"]]
                print(f"  {row['source_id']}: + {AGE_MIN_CODE}={low}, {AGE_MAX_CODE}={high}")
            return 0
        if args.backup:
            with open(args.backup, "a", encoding="utf-8") as backup:
                for row in targets:
                    backup.write(json.dumps(
                        {"source_id": row["source_id"], "conditions": row["conditions"]}, ensure_ascii=False,
                    ) + "\n")
        with connection.transaction(), connection.cursor() as cursor:
            cursor.executemany(APPEND_AGE, [
                (Jsonb([f"{AGE_MIN_CODE}={ages[row['source_id']][0]}", f"{AGE_MAX_CODE}={ages[row['source_id']][1]}"]),
                 row["source_id"])
                for row in targets
            ])
        print(f"나이 코드를 덧붙인 공고 {len(targets)}건")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
