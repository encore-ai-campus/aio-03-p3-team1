import re
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from psycopg import sql

from app.core.database import Database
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
    """The snapshot search reads, and the newest finished run (which may have failed)."""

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


class PostgresNoticeRepository:
    def __init__(self, database: Database):
        self._database = database

    def source_status(self) -> dict[str, SourceStatus]:
        with self._database.connection() as conn:
            rows = conn.execute(
                """
                select s.source, published.id as published_id, published.published_at,
                       completed.id as completed_id
                  from (values ('gov24'), ('bizinfo')) as s (source)
                  left join lateral (
                      select id, published_at from public.collection_source_runs
                       where source = s.source and published_at is not null
                       order by published_at desc limit 1
                  ) as published on true
                  left join lateral (
                      select id from public.collection_source_runs
                       where source = s.source and finished_at is not null
                       order by finished_at desc limit 1
                  ) as completed on true
                """
            ).fetchall()
        result = {}
        for row in rows:
            published = None
            if row["published_id"] is not None:
                published = SourceVersion(
                    source=row["source"],
                    dataset_version_id=row["published_id"],
                    collected_at=row["published_at"],
                    latest_attempt_failed=row["completed_id"] != row["published_id"],
                )
            result[row["source"]] = SourceStatus(row["source"], published, row["completed_id"])
        return result

    def search(self, query: SearchQuery) -> tuple[int, list[Notice]]:
        params: dict[str, object] = {
            "sources": list(query.sources),
            "audience": query.audience,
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
                "(n.title ilike {p} or n.summary_text ilike {p} or n.target_text ilike {p} or n.category ilike {p})"
            ).format(p=placeholder))
            scores.append(sql.SQL(
                "(case when n.title ilike {p} then 2 when n.summary_text ilike {p} "
                "or n.target_text ilike {p} or n.category ilike {p} then 1 else 0 end)"
            ).format(p=placeholder))
        keyword_filter = (
            sql.SQL(" and ").join(matches) if query.match_all else sql.SQL(" or ").join(matches)
        ) if matches else sql.SQL("true")
        score = sql.SQL(" + ").join(scores) if scores else sql.SQL("0::int")

        statement = sql.SQL(
            """
            with published as (
                select distinct on (source) id, source
                  from public.collection_source_runs
                 where published_at is not null and source = any(%(sources)s)
                 order by source, published_at desc
            )
            select published.source, n.external_id, n.title, n.source_url, n.target_text,
                   n.summary_text, n.region, n.category, n.deadline,
                   coalesce(n.criteria -> 'audiences', '[]'::jsonb) as audiences,
                   count(*) over () as total
              from public.notices as n
              join published on published.id = n.dataset_version_id
             where ({keyword_filter})
               and (%(audience)s::text is null or n.criteria -> 'audiences' ? %(audience)s::text)
               and (%(include_closed)s or n.deadline is null or n.deadline >= current_date)
             order by {score} desc, n.deadline asc nulls last, n.title, n.external_id
             limit %(limit)s offset %(offset)s
            """
        ).format(keyword_filter=keyword_filter, score=score)
        with self._database.connection() as conn:
            rows = conn.execute(statement, params).fetchall()
        total = rows[0]["total"] if rows else 0
        return total, [Notice.model_validate({k: v for k, v in row.items() if k != "total"}) for row in rows]
