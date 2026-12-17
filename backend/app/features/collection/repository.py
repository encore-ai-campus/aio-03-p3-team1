from typing import Protocol
from uuid import UUID

from psycopg.errors import UniqueViolation
from psycopg.types.json import Jsonb

from app.core.database import Database
from app.features.collection.mapping import NoticeRecord
from app.features.collection.public_api import Source


class DuplicateRun(Exception):
    """The same GitHub Actions run and attempt was already recorded."""


class CollectionRepository(Protocol):
    def start_run(self, github_run_id: int | None, github_run_attempt: int | None) -> UUID: ...
    def start_source(self, run_id: UUID, source: Source) -> UUID: ...
    def publish_source(self, source_run_id: UUID, notices: list[NoticeRecord]) -> None: ...
    def fail_source(self, source_run_id: UUID, error_code: str, *, fetched: bool) -> None: ...
    def finish_run(self, run_id: UUID, status: str) -> None: ...


class PostgresCollectionRepository:
    """Records collection runs and upserts the collected notices into public.notice."""

    def __init__(self, database: Database):
        self._database = database

    def start_run(self, github_run_id: int | None, github_run_attempt: int | None) -> UUID:
        trigger = "api" if github_run_id is None else "github_actions"
        with self._database.connection() as conn:
            try:
                row = conn.execute(
                    """
                    insert into public.collection_runs (github_run_id, github_run_attempt, trigger)
                    values (%s, %s, %s) returning id
                    """,
                    (github_run_id, github_run_attempt, trigger),
                ).fetchone()
            except UniqueViolation:
                raise DuplicateRun from None
        return row["id"]

    def start_source(self, run_id: UUID, source: Source) -> UUID:
        with self._database.connection() as conn:
            row = conn.execute(
                "insert into public.collection_source_runs (collection_run_id, source) values (%s, %s) returning id",
                (run_id, source),
            ).fetchone()
            conn.execute(
                "insert into public.collection_attempts (source_run_id, attempt_no) values (%s, 1)",
                (row["id"],),
            )
        return row["id"]

    def publish_source(self, source_run_id: UUID, notices: list[NoticeRecord]) -> None:
        """Upsert into public.notice and mark the source run succeeded, in one transaction.

        Raw fields from the API overwrite the row. Fields the bulk loader derived and the
        API does not give (region, conditions, a gov24 URL with svcSeq) keep their stored value.
        """
        with self._database.connection() as conn, conn.cursor() as cursor:
            cursor.executemany(
                """
                insert into public.notice as n (
                    source, source_id, title, agency, agency_type, target, region, category, summary,
                    apply_method, deadline_type, deadline_text, deadline_end, conditions, url,
                    updated_at, data_as_of
                ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now())
                on conflict (source, source_id) do update set
                    title = excluded.title,
                    agency = coalesce(excluded.agency, n.agency),
                    agency_type = coalesce(excluded.agency_type, n.agency_type),
                    target = coalesce(excluded.target, n.target),
                    region = coalesce(n.region, excluded.region),
                    category = coalesce(excluded.category, n.category),
                    summary = coalesce(excluded.summary, n.summary),
                    apply_method = coalesce(excluded.apply_method, n.apply_method),
                    deadline_type = case when excluded.deadline_end is not null
                                         then excluded.deadline_type
                                         else coalesce(n.deadline_type, excluded.deadline_type) end,
                    deadline_text = coalesce(excluded.deadline_text, n.deadline_text),
                    deadline_end = excluded.deadline_end,
                    conditions = coalesce(n.conditions, excluded.conditions),
                    url = coalesce(n.url, excluded.url),
                    updated_at = coalesce(excluded.updated_at, n.updated_at),
                    data_as_of = excluded.data_as_of
                """,
                [
                    (
                        n.source, n.source_id, n.title, n.agency, n.agency_type, n.target, n.region,
                        n.category, n.summary, n.apply_method, n.deadline_type, n.deadline_text,
                        n.deadline_end, None if n.conditions is None else Jsonb(n.conditions), n.url,
                        n.updated_at,
                    )
                    for n in notices
                ],
            )
            cursor.execute(
                """
                update public.collection_attempts
                   set fetch_status = 'succeeded', validation_status = 'passed', finished_at = now()
                 where source_run_id = %s and attempt_no = 1
                """,
                (source_run_id,),
            )
            cursor.execute(
                """
                update public.collection_source_runs
                   set status = 'succeeded', finished_at = now(), published_at = now(), notice_count = %s
                 where id = %s and status = 'running'
                """,
                (len(notices), source_run_id),
            )

    def fail_source(self, source_run_id: UUID, error_code: str, *, fetched: bool) -> None:
        with self._database.connection() as conn:
            conn.execute(
                """
                update public.collection_attempts
                   set fetch_status = %s, validation_status = %s, finished_at = now(), error_code = %s
                 where source_run_id = %s and attempt_no = 1 and finished_at is null
                """,
                (
                    "succeeded" if fetched else "failed",
                    "failed" if fetched else "skipped",
                    error_code,
                    source_run_id,
                ),
            )
            conn.execute(
                """
                update public.collection_source_runs
                   set status = 'failed', finished_at = now(), error_code = %s
                 where id = %s and status = 'running'
                """,
                (error_code, source_run_id),
            )

    def finish_run(self, run_id: UUID, status: str) -> None:
        with self._database.connection() as conn:
            conn.execute(
                """
                update public.collection_runs set status = %s, finished_at = now()
                 where id = %s and status = 'running'
                """,
                (status, run_id),
            )
