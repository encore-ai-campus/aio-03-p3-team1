from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from psycopg import Connection
from psycopg.errors import UndefinedTable
from psycopg.types.json import Jsonb

from app.core.database import Database, DatabaseUnavailable
from app.core.errors import ApiError
from app.features.consultations.schemas import ConfirmedConditions
from app.features.user_state.schemas import BenefitState, BenefitStatePatch


def merge_conditions(current: ConfirmedConditions, patch: ConfirmedConditions) -> ConfirmedConditions:
    conditions = current.model_dump(exclude_none=True)
    for section, values in patch.model_dump(exclude_unset=True).items():
        if values is None:
            conditions.pop(section, None)
            continue

        merged = conditions.get(section, {}) | values
        confirmed = {field: value for field, value in merged.items() if value is not None}
        if confirmed:
            conditions[section] = confirmed
        else:
            conditions.pop(section, None)
    return ConfirmedConditions.model_validate(conditions)


def merge_benefit_state(current: BenefitState, patch: BenefitStatePatch) -> BenefitState:
    checks = current.document_checks | patch.document_checks
    return BenefitState(
        benefit_id=current.benefit_id,
        saved=current.saved if patch.saved is None else patch.saved,
        planned=current.planned if patch.planned is None else patch.planned,
        document_checks={document_id: True for document_id, checked in checks.items() if checked},
    )


class PostgresUserState:
    def __init__(self, database: Database):
        self._database = database

    @contextmanager
    def _connection(self) -> Iterator[Connection]:
        try:
            with self._database.connection() as connection:
                yield connection
        except (DatabaseUnavailable, UndefinedTable):
            raise ApiError(503, "USER_STATE_UNAVAILABLE", "지금은 사용자 설정을 불러오거나 저장할 수 없습니다.") from None

    def get_conditions(self, user_id: UUID) -> ConfirmedConditions:
        with self._connection() as connection:
            row = connection.execute(
                "select conditions from public.user_benefit_conditions where user_id = %s",
                (user_id,),
            ).fetchone()
        return ConfirmedConditions.model_validate(row["conditions"] if row is not None else {})

    def patch_conditions(self, user_id: UUID, patch: ConfirmedConditions) -> ConfirmedConditions:
        with self._connection() as connection:
            connection.execute(
                "insert into public.user_benefit_conditions (user_id) values (%s) on conflict do nothing",
                (user_id,),
            )
            row = connection.execute(
                "select conditions from public.user_benefit_conditions where user_id = %s for update",
                (user_id,),
            ).fetchone()
            result = merge_conditions(ConfirmedConditions.model_validate(row["conditions"]), patch)
            connection.execute(
                "update public.user_benefit_conditions set conditions = %s where user_id = %s",
                (Jsonb(result.model_dump(mode="json", exclude_none=True)), user_id),
            )
        return result

    def list_benefits(self, user_id: UUID, *, saved: bool | None, planned: bool | None) -> list[BenefitState]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                select benefit_id, saved, planned, document_checks
                  from public.user_benefit_states
                 where user_id = %s and (saved or planned or document_checks <> '{}'::jsonb)
                   and (%s::boolean is null or saved = %s::boolean)
                   and (%s::boolean is null or planned = %s::boolean)
                 order by updated_at desc, benefit_id
                """,
                (user_id, saved, saved, planned, planned),
            ).fetchall()
        return [BenefitState.model_validate(row) for row in rows]

    def patch_benefit(self, user_id: UUID, benefit_id: str, patch: BenefitStatePatch) -> BenefitState:
        with self._connection() as connection:
            if patch.enables_any_state:
                # A new row gives concurrent partial edits one row to lock.
                connection.execute(
                    """
                    insert into public.user_benefit_states (user_id, benefit_id)
                    values (%s, %s) on conflict do nothing
                    """,
                    (user_id, benefit_id),
                )
            row = connection.execute(
                """
                select benefit_id, saved, planned, document_checks
                  from public.user_benefit_states
                 where user_id = %s and benefit_id = %s for update
                """,
                (user_id, benefit_id),
            ).fetchone()
            if row is None:
                return BenefitState(benefit_id=benefit_id)

            current = BenefitState.model_validate(row)
            result = merge_benefit_state(current, patch)
            if result != current:
                connection.execute(
                    """
                    update public.user_benefit_states
                       set saved = %s, planned = %s, document_checks = %s, updated_at = now()
                     where user_id = %s and benefit_id = %s
                    """,
                    (result.saved, result.planned, Jsonb(result.document_checks), user_id, benefit_id),
                )
        return result
