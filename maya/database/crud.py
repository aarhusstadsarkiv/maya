"""Single-table operations and custom queries on a caller-owned transaction."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from itertools import groupby
from os import PathLike
from typing import Any

import aiosqlite

from maya.database.connection import DatabaseConnection
from maya.database.sql_builder import SQLBuilder

RowDict = dict[str, Any]


class CRUD:
    def __init__(self, connection: aiosqlite.Connection):
        self.connection = connection

    async def query(self, query: str, values: dict | None = None) -> list[RowDict]:
        async with self.connection.execute(query, values or {}) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    async def query_one(self, query: str, values: dict | None = None) -> RowDict | None:
        async with self.connection.execute(query, values or {}) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row is not None else None

    async def last_insert_id(self) -> int:
        row = await self.query_one("SELECT last_insert_rowid() AS last_insert_id")
        if row is None:
            raise RuntimeError("last_insert_rowid() returned no rows")
        return row["last_insert_id"]

    async def insert(self, table: str, insert_values: dict):
        query = SQLBuilder(table).build_insert(insert_values)
        await self.connection.execute(query, insert_values)

    async def replace(self, table: str, update_insert_values: dict, filters: dict):
        """Update matching rows or insert a new row without deleting related data."""
        if await self.exists(table, filters):
            await self.update(table, update_insert_values, filters)
        else:
            await self.insert(table, update_insert_values)

    async def insert_many(self, table: str, insert_values_many: list[dict]):
        # Batch adjacent rows with the same columns, preserving order and SQLite defaults.
        for _, group in groupby(insert_values_many, key=lambda row: frozenset(row)):
            rows = list(group)
            query = SQLBuilder(table).build_insert(rows[0])
            await self.connection.executemany(query, rows)

    async def select(
        self,
        table: str,
        columns: list | None = None,
        filters: dict | None = None,
        order_by: list | None = None,
        limit_offset: tuple = (),
    ) -> list[RowDict]:
        query = SQLBuilder(table).build_select(columns, filters, order_by, limit_offset)
        return await self.query(query, filters)

    async def select_one(self, table: str, columns: list | None = None, filters: dict | None = None) -> RowDict:
        query = SQLBuilder(table).build_select(columns, filters, limit_offset=(1, 0))
        return await self.query_one(query, filters) or {}

    async def update(self, table: str, update_values: dict, filters: dict):
        builder = SQLBuilder(table)
        query = builder.build_update(update_values, filters)
        await self.connection.execute(query, builder.get_execute_values())

    async def delete(self, table: str, filters: dict):
        query = SQLBuilder(table).build_delete(filters)
        await self.connection.execute(query, filters)

    async def exists(self, table: str, filters: dict) -> bool:
        query = SQLBuilder(table).build_select(filters=filters)
        row = await self.query_one(f"SELECT EXISTS ({query}) AS found", filters)
        return bool(row and row["found"])

    async def count(self, table: str, filters: dict, column: str = "*") -> int:
        row = await self.query_one(SQLBuilder(table).build_count(column, filters), filters)
        if row is None:
            raise RuntimeError("COUNT query returned no rows")
        return row["num_rows"]


@asynccontextmanager
async def crud_transaction(database_url: str | PathLike[str], *, write: bool = False) -> AsyncIterator[CRUD]:
    """Supply one CRUD instance for all operations in a transaction."""
    database = DatabaseConnection(database_url)
    scope = database.write_transaction_scope_async if write else database.transaction_scope_async
    async with scope() as connection:
        yield CRUD(connection)
