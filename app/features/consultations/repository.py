from typing import Protocol
from uuid import UUID

from psycopg.types.json import Jsonb

from app.core.database import Database
from app.features.consultations.execution import ConsultationExecution, WorkflowUnavailable
from app.features.consultations.schemas import ConsultationTrace, TraceStep


class ConsultationRepository(Protocol):
    def turn_context(self, turn_id: UUID, user_id: UUID) -> dict | None: ...
    def save_turn(self, turn_id: UUID, user_id: UUID, context: dict) -> None: ...
    def start(self, request_id: UUID, user_id: UUID) -> None: ...
    def save_step(self, request_id: UUID, step: TraceStep) -> None: ...
    def finish(self, execution: ConsultationExecution) -> None: ...
    def fail(self, request_id: UUID, code: str, failure: WorkflowUnavailable | None = None) -> None: ...
    def trace(self, request_id: UUID, user_id: UUID) -> ConsultationTrace | None: ...


# One row per node: a running row is replaced by the node's result, and a finished row is never
# overwritten, so live writes and the final trace write can repeat without duplicating steps.
UPSERT_STEP = """
    insert into public.consultation_steps (
        id, consultation_id, node, status, started_at, finished_at, error_code, summary
    ) values (%s, %s, %s, %s, %s, %s, %s, %s)
    on conflict (consultation_id, node) do update
       set id = excluded.id, status = excluded.status, started_at = excluded.started_at,
           finished_at = excluded.finished_at, error_code = excluded.error_code, summary = excluded.summary
     where public.consultation_steps.status = 'running'
"""


def step_row(request_id: UUID, step: TraceStep) -> tuple:
    return (
        step.task_id, request_id, step.node, step.status, step.started_at,
        step.finished_at, step.error_code, Jsonb(trace_summary(step.summary)),
    )


def trace_summary(summary: dict) -> dict:
    result = {}
    for key in ("candidate_count", "match_count", "not_match_count", "needs_review_count", "attempt_count"):
        value = summary.get(key)
        if type(value) is int and value >= 0:
            result[key] = value
    for key in ("candidate_external_ids", "condition_fields"):
        value = summary.get(key)
        if isinstance(value, list) and all(isinstance(item, str) for item in value):
            result[key] = value
    for key in ("fallback_used", "recovered"):
        if isinstance(summary.get(key), bool):
            result[key] = summary[key]
    if summary.get("agent") in ("gov24", "bizinfo"):
        result["agent"] = summary["agent"]
    if summary.get("planning_mode") in ("model", "rules", "fallback"):
        result["planning_mode"] = summary["planning_mode"]
    if summary.get("retry_error_code") == "DATABASE_UNAVAILABLE":
        result["retry_error_code"] = summary["retry_error_code"]
    agents = summary.get("agents")
    if isinstance(agents, list) and all(agent in ("gov24", "bizinfo") for agent in agents):
        result["agents"] = agents
    return result


class PostgresConsultationRepository:
    def __init__(self, database: Database):
        self._database = database

    def turn_context(self, turn_id: UUID, user_id: UUID) -> dict | None:
        with self._database.connection() as conn:
            row = conn.execute(
                "select context from public.consultation_chat_turns where id = %s and user_id = %s",
                (turn_id, user_id),
            ).fetchone()
        return row["context"] if row else None

    def save_turn(self, turn_id: UUID, user_id: UUID, context: dict) -> None:
        with self._database.connection() as conn:
            conn.execute(
                "insert into public.consultation_chat_turns (id, user_id, context) values (%s, %s, %s)",
                (turn_id, user_id, Jsonb(context)),
            )

    def start(self, request_id: UUID, user_id: UUID) -> None:
        with self._database.connection() as conn:
            conn.execute(
                "insert into public.consultations (id, user_id, status) values (%s, %s, 'running')",
                (request_id, user_id),
            )

    def save_step(self, request_id: UUID, step: TraceStep) -> None:
        with self._database.connection() as conn:
            conn.execute(UPSERT_STEP, step_row(request_id, step))

    def fail(self, request_id: UUID, code: str, failure: WorkflowUnavailable | None = None) -> None:
        with self._database.connection() as conn, conn.cursor() as cursor:
            updated = cursor.execute(
                """
                update public.consultations
                   set status = 'failed', finished_at = now(), error_code = %s
                 where id = %s and status = 'running'
                returning id
                """,
                (code, request_id),
            ).fetchone()
            if updated and failure is not None:
                self._write_trace(cursor, request_id, failure.sources, failure.steps, {})
            if updated:
                # A step that never reported its end stopped with the consultation.
                cursor.execute(
                    """
                    update public.consultation_steps
                       set status = 'failed', finished_at = greatest(now(), started_at), error_code = %s
                     where consultation_id = %s and status = 'running'
                    """,
                    (code, request_id),
                )

    def finish(self, execution: ConsultationExecution) -> None:
        result = execution.response
        with self._database.connection() as conn, conn.cursor() as cursor:
            updated = cursor.execute(
                """
                update public.consultations
                   set status = %s, answer_mode = %s, finished_at = now()
                 where id = %s and status = 'running'
                returning id
                """,
                (result.status, result.answer_mode, result.request_id),
            ).fetchone()
            if updated is None:
                raise RuntimeError("Consultation was already finalized or missing")
            self._write_trace(
                cursor, result.request_id, result.sources, execution.steps, execution.latest_source_runs,
            )

    @staticmethod
    def _write_trace(cursor, request_id, sources, steps, latest_source_runs) -> None:
        cursor.executemany(
            """
            insert into public.consultation_sources (
                consultation_id, source, dataset_version_id,
                latest_completed_source_run_id, search_status, freshness,
                candidate_count, error_code, collected_at
            ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            [
                (
                    request_id, source.source, source.dataset_version_id,
                    latest_source_runs.get(source.source),
                    source.search_status, source.freshness,
                    source.candidate_count, source.error_code, source.collected_at,
                )
                for source in sources
            ],
        )
        cursor.executemany(UPSERT_STEP, [step_row(request_id, step) for step in steps])

    def trace(self, request_id: UUID, user_id: UUID) -> ConsultationTrace | None:
        with self._database.connection() as conn:
            conn.execute("set transaction isolation level repeatable read read only")
            record = conn.execute(
                """
                select id as request_id, status, started_at, finished_at
                  from public.consultations
                 where id = %s and user_id = %s
                """,
                (request_id, user_id),
            ).fetchone()
            if record is None:
                return None
            steps = conn.execute(
                """
                select id as task_id, node, status, started_at, finished_at, error_code, summary
                  from public.consultation_steps
                 where consultation_id = %s
                 order by case node
                    when 'PLAN' then 0
                    when 'PERSONAL' then 1
                    when 'BUSINESS' then 2
                    when 'VERIFY' then 3
                    when 'RESPONSE' then 4
                 end
                """,
                (request_id,),
            ).fetchall()
            sources = conn.execute(
                """
                select searches.source, searches.search_status, searches.candidate_count,
                       searches.dataset_version_id, coalesce(searches.collected_at, version.published_at) as collected_at,
                       searches.freshness, searches.error_code
                  from public.consultation_sources as searches
                  left join public.collection_source_runs as version
                    on version.id = searches.dataset_version_id and version.source = searches.source
                 where searches.consultation_id = %s
                 order by case searches.source when 'gov24' then 0 else 1 end
                """,
                (request_id,),
            ).fetchall()
        return ConsultationTrace(
            **record,
            steps=[{**step, "summary": trace_summary(step["summary"])} for step in steps],
            sources=sources,
        )
