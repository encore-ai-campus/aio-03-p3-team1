import re
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from psycopg import sql

from app.core.database import Database
from app.features.collection.mapping import BUSINESS_USER_TYPES, PERSONAL_USER_TYPES, audiences_for
from app.features.notices.schemas import Audience, Notice, SourceVersion


@dataclass
class SearchQuery:
    terms: list[str]
    match_all: bool = True
    audience: Audience | None = None
    sources: tuple[str, ...] = ("gov24", "bizinfo")
    include_closed: bool = False
    limit: int = 20
    offset: int = 0


@dataclass
class SourceStatus:
    """`published` is None when public.notice has no rows for the source."""

    source: str
    published: SourceVersion | None
    latest_completed_id: UUID | None


class NoticeRepository(Protocol):
    def source_status(self) -> dict[str, SourceStatus]: ...
    def search(self, query: SearchQuery) -> tuple[int, list[Notice]]: ...


def split_terms(text: str | None, limit: int = 5) -> list[str]:
    return list(dict.fromkeys(part for part in re.split(r"\s+", text or "") if part))[:limit]


def _like(term: str) -> str:
    return "%" + re.sub(r"([\\%_])", r"\\\1", term) + "%"


def _any_like(kinds: tuple[str, ...]) -> list[str]:
    return [_like(kind) for kind in kinds]


class PostgresNoticeRepository:
    """Reads public.notice: the bulk-loaded rows plus whatever POST /api/v1/collections upserted."""

    def __init__(self, database: Database):
        self._database = database

    def source_status(self) -> dict[str, SourceStatus]:
        with self._database.connection() as conn:
            rows = conn.execute(
                """
                select s.source, stats.notice_count, stats.collected_at,
                       published.id as published_id, completed.id as completed_id,
                       completed.status as completed_status
                  from (values ('gov24'), ('bizinfo')) as s (source)
                  cross join lateral (
                      select count(*) as notice_count, max(data_as_of) as collected_at
                        from public.notice where source = s.source
                  ) as stats
                  left join lateral (
                      select id from public.collection_source_runs
                       where source = s.source and published_at is not null
                       order by published_at desc limit 1
                  ) as published on true
                  left join lateral (
                      select id, status from public.collection_source_runs
                       where source = s.source and finished_at is not null
                       order by finished_at desc limit 1
                  ) as completed on true
                """
            ).fetchall()
        result = {}
        for row in rows:
            published = None
            if row["notice_count"]:
                published = SourceVersion(
                    source=row["source"],
                    notice_count=row["notice_count"],
                    collected_at=row["collected_at"],
                    dataset_version_id=row["published_id"],
                    latest_attempt_failed=row["completed_status"] == "failed",
                )
            result[row["source"]] = SourceStatus(row["source"], published, row["completed_id"])
        return result

    def search(self, query: SearchQuery) -> tuple[int, list[Notice]]:
        params: dict[str, object] = {
            "sources": list(query.sources),
            "audience": query.audience,
            "personal_kinds": _any_like(PERSONAL_USER_TYPES),
            "business_kinds": _any_like(BUSINESS_USER_TYPES),
            "include_closed": query.include_closed,
            "limit": query.limit,
            "offset": query.offset,
        }
        matches, scores = [], []
        for index, term in enumerate(query.terms):
            name = f"term{index}"
            params[name] = _like(term)
            placeholder = sql.Placeholder(name)
            matches.append(sql.SQL(
                "(n.title ilike {p} or n.summary ilike {p} or n.target ilike {p} "
                "or n.category ilike {p} or n.agency ilike {p} or n.region ilike {p})"
            ).format(p=placeholder))
            scores.append(sql.SQL(
                "(case when n.title ilike {p} then 2 when n.summary ilike {p} or n.target ilike {p} "
                "or n.category ilike {p} or n.agency ilike {p} or n.region ilike {p} then 1 else 0 end)"
            ).format(p=placeholder))
        keyword_filter = (
            sql.SQL(" and ").join(matches) if query.match_all else sql.SQL(" or ").join(matches)
        ) if matches else sql.SQL("true")
        score = sql.SQL(" + ").join(scores) if scores else sql.SQL("0::int")

        # 일반: gov24 rows whose target names 개인/가구 (or has none).
        # 사업자: every bizinfo row, and gov24 rows whose target names 소상공인/법인/단체 등.
        statement = sql.SQL(
            """
            select n.source, n.source_id as external_id, n.title, n.url as source_url, n.agency,
                   n.target as target_text, n.summary as summary_text, n.region, n.category,
                   n.deadline_type, n.deadline_text, n.deadline_end as deadline,
                   count(*) over () as total
              from public.notice as n
             where n.source = any(%(sources)s)
               and ({keyword_filter})
               and (
                   %(audience)s::text is null
                   or (%(audience)s::text = 'personal' and n.source = 'gov24'
                       and (n.target is null or n.target ilike any(%(personal_kinds)s)))
                   or (%(audience)s::text = 'business'
                       and (n.source = 'bizinfo' or n.target ilike any(%(business_kinds)s)))
               )
               and (%(include_closed)s or n.deadline_end is null or n.deadline_end >= current_date)
             order by {score} desc, n.deadline_end asc nulls last, n.title, n.source, n.source_id
             limit %(limit)s offset %(offset)s
            """
        ).format(keyword_filter=keyword_filter, score=score)
        with self._database.connection() as conn:
            rows = conn.execute(statement, params).fetchall()
        total = rows[0]["total"] if rows else 0
        return total, [
            Notice.model_validate({
                **{k: v for k, v in row.items() if k != "total"},
                "audiences": audiences_for(row["source"], row["target_text"]),
            })
            for row in rows
        ]
