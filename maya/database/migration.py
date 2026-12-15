"""Apply ordered SQL migrations, committing each key with its schema and data changes."""

import logging
import sqlite3
from collections.abc import Iterator

from maya.database.connection import SQLITE_CONNECTION_TIMEOUT_SECONDS

log = logging.getLogger(__name__)

MIGRATION_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS migrations (
    id INTEGER PRIMARY KEY,
    migration_key TEXT NOT NULL,
    applied_at TEXT DEFAULT CURRENT_TIMESTAMP
) STRICT;
"""


def _statements(sql: str) -> Iterator[str]:
    """Respect semicolons in strings, comments and trigger bodies.

    Execute individual statements because sqlite3.executescript can commit
    an open transaction before running the script.
    """
    start = 0
    for index, char in enumerate(sql):
        if char == ";" and sqlite3.complete_statement(sql[start : index + 1]):
            yield sql[start : index + 1]
            start = index + 1
    if sql[start:].strip():
        yield sql[start:]


class Migration:
    def __init__(self, db_path, migrations):
        self.migrations = migrations
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, timeout=SQLITE_CONNECTION_TIMEOUT_SECONDS, isolation_level=None)
        try:
            self.cursor = self.conn.cursor()
            self.cursor.execute(MIGRATION_TABLE_SQL)
        except BaseException:
            self.conn.close()
            raise

    def _has_migration_been_applied(self, migration_key):
        self.cursor.execute("SELECT 1 FROM migrations WHERE migration_key = ?", (migration_key,))
        return self.cursor.fetchone() is not None

    def _apply_migration(self, migration_key, sql):
        with self.conn:
            # Check under the write lock so two runners cannot apply the same key.
            self.cursor.execute("BEGIN IMMEDIATE")
            if self._has_migration_been_applied(migration_key):
                return
            for statement in _statements(sql):
                self.cursor.execute(statement)
            self.cursor.execute("INSERT INTO migrations (migration_key) VALUES (?)", (migration_key,))
        log.info("Migration %s applied", migration_key)

    def run_migrations(self):
        for migration_key, sql in self.migrations.items():
            self._apply_migration(migration_key, sql)

    def close(self):
        self.conn.close()
