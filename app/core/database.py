from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

from app.core.config import Settings


class DatabaseUnavailable(Exception):
    pass


class Database:
    def __init__(self, settings: Settings):
        self._url = settings.database_url
        self._timeout = settings.database_timeout_seconds

    @contextmanager
    def connection(self) -> Iterator[psycopg.Connection]:
        if self._url is None:
            raise DatabaseUnavailable
        try:
            with psycopg.connect(
                self._url.get_secret_value(),
                row_factory=dict_row,
                connect_timeout=self._timeout,
                options=f"-c statement_timeout={self._timeout * 1000}",
            ) as connection:
                yield connection
        except psycopg.OperationalError as exc:
            raise DatabaseUnavailable from exc

    def ready(self) -> bool:
        try:
            with self.connection() as connection:
                connection.execute("select id from public.consultations limit 0")
        except (DatabaseUnavailable, psycopg.Error):
            return False
        return True
