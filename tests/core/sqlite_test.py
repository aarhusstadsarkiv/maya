"""SQLite transaction and migration tests independent of site configuration."""

import asyncio
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase, TestCase

from maya.core.migration import Migration
from maya.database.connection import DatabaseConnection
from maya.database.crud import crud_transaction
from maya.database.sql_builder import SQLBuilder
from maya.migrations.default import migrations_default


class MigrationTest(TestCase):
    def test_failed_migration_can_be_retried_without_reverting_previous_keys(self):
        scripts = {
            "initial": "CREATE TABLE items (id INTEGER PRIMARY KEY);",
            "extend": "ALTER TABLE items ADD COLUMN label TEXT; INSERT INTO missing VALUES (1);",
        }
        with closing(Migration(":memory:", scripts)) as migration:
            with self.assertRaises(sqlite3.OperationalError):
                migration.run_migrations()
            db = migration.conn
            self.assertFalse(db.in_transaction)
            self.assertEqual(db.execute("SELECT migration_key FROM migrations").fetchall(), [("initial",)])
            self.assertEqual([row[1] for row in db.execute("PRAGMA table_info(items)")], ["id"])
            scripts["extend"] = "ALTER TABLE items ADD COLUMN label TEXT; INSERT INTO items VALUES (1, 'a;b');"
            migration.run_migrations()
            migration.run_migrations()
            self.assertEqual(db.execute("SELECT * FROM items").fetchall(), [(1, "a;b")])

    def test_trigger_and_comments_are_not_split_at_internal_semicolons(self):
        script = """
        CREATE TABLE items (id INTEGER);
        CREATE TABLE audit (id INTEGER);
        -- This is a comment; ignore it.
        CREATE TRIGGER record_insert AFTER INSERT ON items BEGIN
            INSERT INTO audit VALUES (new.id);
            INSERT INTO audit VALUES (new.id + 1);
        END;
        INSERT INTO items VALUES (1)
        """
        with closing(Migration(":memory:", {"trigger": script})) as migration:
            migration.run_migrations()
            self.assertEqual(migration.conn.execute("SELECT id FROM audit ORDER BY id").fetchall(), [(1,), (2,)])

    def test_default_migrations_are_idempotent(self):
        with closing(Migration(":memory:", migrations_default)) as migration:
            migration.run_migrations()
            migration.run_migrations()
            self.assertEqual(migration.conn.execute("SELECT COUNT(*) FROM migrations").fetchone()[0], len(migrations_default))

    def test_invalid_statements_are_rejected_before_execution(self):
        builder = SQLBuilder("items")
        with self.assertRaises(ValueError):
            builder.build_delete({})
        with self.assertRaises(ValueError):
            builder.build_update({"label": "other"}, {})
        with self.assertRaises(ValueError):
            builder.build_select(order_by=[("label", "unknown")])


class TransactionTest(IsolatedAsyncioTestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "data.db"
        self.db = DatabaseConnection(self.path)
        with self.db.write_transaction_scope_sync() as connection:
            connection.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, label TEXT DEFAULT 'default')")

    def test_sync_rollback_and_close(self):
        with self.assertRaisesRegex(RuntimeError, "abort"):
            with self.db.write_transaction_scope_sync() as connection:
                connection.execute("INSERT INTO items DEFAULT VALUES")
                raise RuntimeError("abort")
        with self.assertRaises(sqlite3.ProgrammingError):
            connection.execute("SELECT 1")
        with self.db.transaction_scope_sync() as reader:
            self.assertEqual(reader.execute("SELECT COUNT(*) FROM items").fetchone()[0], 0)

    async def test_cancelled_write_rolls_back_and_releases_lock(self):
        inserted = asyncio.Event()

        async def write():
            async with crud_transaction(self.path, write=True) as crud:
                await crud.insert("items", {"label": "pending"})
                inserted.set()
                await asyncio.Event().wait()

        task = asyncio.create_task(write())
        await asyncio.wait_for(inserted.wait(), timeout=5)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        async with crud_transaction(self.path, write=True) as crud:
            self.assertEqual(await crud.count("items", {}), 0)

    async def test_concurrent_reader_sees_only_committed_rows(self):
        async with crud_transaction(self.path, write=True) as writer:
            await writer.insert("items", {"label": "new"})
            async with crud_transaction(self.path) as reader:
                self.assertFalse(await reader.exists("items", {}))
        async with crud_transaction(self.path) as reader:
            self.assertTrue(await reader.exists("items", {}))

    async def test_filter_and_new_value_can_use_the_same_column(self):
        async with crud_transaction(self.path, write=True) as crud:
            await crud.insert_many("items", [{"label": "old"}, {"label": "other"}])
            await crud.update("items", {"label": "new"}, {"label": "old"})
            self.assertEqual(await crud.select("items", ["label"], order_by=[("id", "ASC")]), [{"label": "new"}, {"label": "other"}])

    async def test_batch_preserves_order_and_per_row_defaults(self):
        async with crud_transaction(self.path, write=True) as crud:
            await crud.insert_many("items", [])
            await crud.insert_many("items", [{"id": 1, "label": None}, {"label": "two", "id": 2}, {"id": 3}, {"label": "four"}])
            self.assertEqual(await crud.last_insert_id(), 4)
            self.assertEqual(await crud.count("items", {}, "label"), 3)
            rows = await crud.select("items", order_by=[("id", "asc")])
            self.assertEqual([row["label"] for row in rows], [None, "two", "default", "four"])

    async def test_missing_column_is_an_error(self):
        async with crud_transaction(self.path) as crud:
            with self.assertRaises(sqlite3.OperationalError):
                await crud.select("items", ["missing"])

    async def test_failed_batch_rolls_back_all_rows(self):
        with self.assertRaises(sqlite3.IntegrityError):
            async with crud_transaction(self.path, write=True) as crud:
                await crud.insert_many("items", [{"id": 1}, {"id": 1}])
        async with crud_transaction(self.path) as crud:
            self.assertEqual(await crud.select("items"), [])
