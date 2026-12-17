import re
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from psycopg import Connection
from psycopg.errors import UndefinedTable

from app.core.database import Database, DatabaseUnavailable
from app.core.errors import ApiError
from app.features.admin.schemas import (
    AdminOverview,
    AdminRun,
    AdminRunDetail,
    AdminRunPage,
    AdminRunStep,
    AdminSystem,
    RunKind,
    RunStatus,
    SourceRunStatus,
)


ERROR_CODE = re.compile(r"[A-Z][A-Z0-9_]{0,63}")

RUNS = """
with runs as (
    select id as run_id, 'collection' as kind, status, started_at, finished_at,
           null::text as error_code
      from public.collection_runs
    union all
    select id as run_id, 'consultation' as kind, status, started_at, finished_at, error_code
      from public.consultations
)
"""

RUN_FILTER = "where (%s::text is null or kind = %s) and (%s::text is null or status = %s)"

RUN_ERROR_COLUMNS = """
    case when kind = 'collection' then array(
        select source_run.error_code
          from public.collection_source_runs as source_run
         where source_run.collection_run_id = runs.run_id and source_run.error_code is not null
         order by source_run.source
    ) else array_remove(array[runs.error_code], null) end as error_codes
"""


def _safe_error(code: str | None) -> str | None:
    return code if code and ERROR_CODE.fullmatch(code) else None


def _run_model(row: dict) -> AdminRun:
    error_codes = [safe for raw in row["error_codes"] if (safe := _safe_error(raw))]
    return AdminRun.model_validate({**row, "error_codes": list(dict.fromkeys(error_codes))})


class PostgresAdminRepository:
    def __init__(self, database: Database):
        self._database = database

    @contextmanager
    def _connection(self) -> Iterator[Connection]:
        try:
            with self._database.connection() as connection:
                connection.execute("set transaction isolation level repeatable read read only")
                yield connection
        except (DatabaseUnavailable, UndefinedTable):
            raise ApiError(503, "ADMIN_UNAVAILABLE", "지금은 운영 정보를 조회할 수 없습니다.") from None

    @staticmethod
    def _source_status(connection: Connection) -> list[SourceRunStatus]:
        rows = connection.execute(
            """
            select names.source, coalesce(latest.status, 'never_run') as status,
                   latest.collection_run_id as run_id, latest.finished_at,
                   published.last_published_at,
                   coalesce(latest.notice_count, 0) as notice_count, latest.error_code
              from (values ('gov24'), ('bizinfo')) as names(source)
              left join lateral (
                    select collection_run_id, status, finished_at, notice_count, error_code
                      from public.collection_source_runs
                     where source = names.source and finished_at is not null
                     order by finished_at desc, id desc
                     limit 1
              ) as latest on true
              left join lateral (
                    select published_at as last_published_at
                      from public.collection_source_runs
                     where source = names.source and published_at is not null
                     order by published_at desc, id desc
                     limit 1
              ) as published on true
             order by names.source
            """
        ).fetchall()
        return [SourceRunStatus.model_validate({**row, "error_code": _safe_error(row["error_code"])}) for row in rows]

    def overview(self) -> AdminOverview:
        collection_counts = dict.fromkeys(("running", "succeeded", "partial", "failed"), 0)
        consultation_counts = dict.fromkeys(("running", "completed", "partial", "failed"), 0)
        counts = {"collection": collection_counts, "consultation": consultation_counts}
        with self._connection() as connection:
            rows = connection.execute(RUNS + "select kind, status, count(*) as count from runs group by kind, status").fetchall()
            for row in rows:
                counts[row["kind"]][row["status"]] = row["count"]
            return AdminOverview(
                collection_counts=collection_counts, consultation_counts=consultation_counts,
                sources=self._source_status(connection),
            )

    def list_runs(self, *, kind: RunKind | None, status: RunStatus | None, page: int, page_size: int) -> AdminRunPage:
        filters = (kind, kind, status, status)
        with self._connection() as connection:
            total = connection.execute(RUNS + "select count(*) as count from runs " + RUN_FILTER, filters).fetchone()
            rows = connection.execute(
                RUNS + f"""
                select run_id, kind, status, started_at, finished_at, {RUN_ERROR_COLUMNS}
                  from runs {RUN_FILTER}
                 order by started_at desc, run_id, kind
                 limit %s offset %s
                """,
                (*filters, page_size, (page - 1) * page_size),
            ).fetchall()
        return AdminRunPage(items=[_run_model(row) for row in rows], total=total["count"], page=page, page_size=page_size)

    def get_run(self, run_id: UUID) -> AdminRunDetail | None:
        with self._connection() as connection:
            row = connection.execute(
                RUNS + f"""
                select run_id, kind, status, started_at, finished_at, {RUN_ERROR_COLUMNS}
                  from runs where run_id = %s order by kind limit 1
                """,
                (run_id,),
            ).fetchone()
            if row is None:
                return None
            run = _run_model(row)
            if run.kind == "collection":
                query = """
                    select source as stage, status, started_at, finished_at, error_code
                      from public.collection_source_runs where collection_run_id = %s
                     order by started_at, source
                """
            else:
                query = """
                    select node as stage, status, started_at, finished_at, error_code
                      from public.consultation_steps where consultation_id = %s
                     order by started_at, id
                """
            steps = connection.execute(query, (run_id,)).fetchall()
        return AdminRunDetail(
            **run.model_dump(),
            steps=[AdminRunStep.model_validate({**step, "error_code": _safe_error(step["error_code"])}) for step in steps],
        )

    def system(self) -> AdminSystem:
        try:
            with self._connection() as connection:
                connection.execute("select id from public.consultations limit 0")
                return AdminSystem(database_status="ready", sources=self._source_status(connection))
        except ApiError as error:
            if error.code != "ADMIN_UNAVAILABLE":
                raise
            return AdminSystem(database_status="unavailable", sources=[])
