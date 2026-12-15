"""One SQLite connection per scope, shared by all operations in that transaction."""

import sqlite3
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, closing, contextmanager
from os import PathLike, fspath

import aiosqlite

SQLITE_BUSY_TIMEOUT_MS = 30_000
SQLITE_CONNECTION_TIMEOUT_SECONDS = SQLITE_BUSY_TIMEOUT_MS / 1000
SQLITE_CONNECTION_PRAGMAS = (
    "PRAGMA journal_mode=WAL;",
    f"PRAGMA busy_timeout={SQLITE_BUSY_TIMEOUT_MS};",
    "PRAGMA synchronous=NORMAL;",
)


class DatabaseConnection:
    """Open deferred transactions by default and reserve the writer for read-modify-write operations."""

    def __init__(self, database_url: str | PathLike[str]):
        self.database_url = database_url

    def get_db_connection_sync(self) -> sqlite3.Connection:
        if not self.database_url:
            raise ValueError("Database URL was not set")
        connection = sqlite3.connect(self.database_url, timeout=SQLITE_CONNECTION_TIMEOUT_SECONDS, isolation_level=None)
        try:
            connection.row_factory = sqlite3.Row
            for pragma in SQLITE_CONNECTION_PRAGMAS:
                connection.execute(pragma).close()
            return connection
        except BaseException:
            connection.close()
            raise

    def transaction_scope_sync(self):
        return self._transaction_scope_sync("BEGIN")

    def write_transaction_scope_sync(self):
        return self._transaction_scope_sync("BEGIN IMMEDIATE")

    @contextmanager
    def _transaction_scope_sync(self, begin: str) -> Iterator[sqlite3.Connection]:
        with closing(self.get_db_connection_sync()) as connection, connection:
            connection.execute(begin).close()
            yield connection

    async def get_db_connection_async(self) -> aiosqlite.Connection:
        if not self.database_url:
            raise ValueError("Database URL was not set")
        connection = await aiosqlite.connect(fspath(self.database_url), timeout=SQLITE_CONNECTION_TIMEOUT_SECONDS, isolation_level=None)
        try:
            connection.row_factory = sqlite3.Row
            for pragma in SQLITE_CONNECTION_PRAGMAS:
                await connection.execute_fetchall(pragma)
            return connection
        except BaseException:
            await connection.close()
            raise

    def transaction_scope_async(self):
        return self._transaction_scope_async("BEGIN")

    def write_transaction_scope_async(self):
        return self._transaction_scope_async("BEGIN IMMEDIATE")

    @asynccontextmanager
    async def _transaction_scope_async(self, begin: str) -> AsyncIterator[aiosqlite.Connection]:
        connection = await self.get_db_connection_async()
        try:
            await connection.execute(begin)
            yield connection
            await connection.commit()
        except BaseException:
            # A cancelled request must also release any write lock.
            await connection.rollback()
            raise
        finally:
            await connection.close()
