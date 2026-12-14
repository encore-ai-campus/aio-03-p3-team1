from datetime import date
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
    """Each source run is a snapshot: notices are written and the run is published in one transaction."""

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
        today = date.today()
        with self._database.connection() as conn, conn.cursor() as cursor:
            cursor.executemany(
                """
                insert into public.notices (
                    dataset_version_id, external_id, title, source_url, target_text, summary_text,
                    region, category, deadline, source_updated_at, criteria, is_closed
                ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                on conflict (dataset_version_id, external_id) do update set
                    title = excluded.title, source_url = excluded.source_url,
                    target_text = excluded.target_text, summary_text = excluded.summary_text,
                    region = excluded.region, category = excluded.category, deadline = excluded.deadline,
                    source_updated_at = excluded.source_updated_at, criteria = excluded.criteria,
                    is_closed = excluded.is_closed
                """,
                [
                    (
                        source_run_id, n.external_id, n.title, n.source_url, n.target_text, n.summary_text,
                        n.region, n.category, n.deadline, n.source_updated_at, Jsonb(n.criteria),
                        n.deadline is not None and n.deadline < today,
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
