"""Inspect and invalidate Maya proxy entries, including in shared SQLite files."""

import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path

from maya.database.connection import SQLITE_CONNECTION_TIMEOUT_SECONDS
from maya.cache import CacheConfig, RECORD_PREFIX, RESOURCE_PREFIX, record_key


@contextmanager
def _existing_cache(path: Path, *, write: bool):
    if not path.exists():
        yield None
        return

    # An inspection of a new installation must never create a database.
    mode = "rw" if write else "ro"
    uri = f"{path.resolve().as_uri()}?mode={mode}"
    with closing(sqlite3.connect(uri, uri=True, timeout=SQLITE_CONNECTION_TIMEOUT_SECONDS)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        table = connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cache'").fetchone()
        yield connection if table else None


def _groups(config: CacheConfig):
    return (("Records", RECORD_PREFIX, config.records), ("Resources", RESOURCE_PREFIX, config.resources))


def status(config: CacheConfig) -> list[str]:
    path = Path(config.database)
    lines = [f"Database: {path} ({'dedicated' if config.dedicated else 'shared'})"]
    with _existing_cache(path, write=False) as connection:
        now = int(time.time())
        if connection is None:
            lines.append("No cache table yet.")
        else:
            lines.append(f"Database file: {path.stat().st_size:,} bytes")
        for label, prefix, ttl in _groups(config):
            total = expired = 0
            if connection is not None:
                cutoff = now - ttl if ttl else None
                total, expired = connection.execute(
                    "SELECT COUNT(*), COUNT(CASE WHEN unix_timestamp <= ? THEN 1 END) FROM cache WHERE key GLOB ?",
                    (cutoff, prefix + "*"),
                ).fetchone()
            if ttl is None:
                lines.append(f"{label}: disabled, {total} stored")
            else:
                lifetime = f"{ttl} seconds" if ttl else "no expiry"
                lines.append(f"{label}: {total} stored, {total - expired} valid, {expired} expired (TTL: {lifetime})")
    return lines


def delete_record(config: CacheConfig, record_id: str) -> int:
    with _existing_cache(Path(config.database), write=True) as connection:
        if connection is None:
            return 0
        return connection.execute("DELETE FROM cache WHERE key = ?", (record_key(record_id),)).rowcount


def clear(config: CacheConfig, *, expired_only: bool) -> int:
    with _existing_cache(Path(config.database), write=True) as connection:
        if connection is None:
            return 0
        now = int(time.time())
        deleted = 0
        for _, prefix, ttl in _groups(config):
            if expired_only:
                if not ttl:
                    continue
                cursor = connection.execute(
                    "DELETE FROM cache WHERE key GLOB ? AND unix_timestamp <= ?", (prefix + "*", now - ttl)
                )
            else:
                cursor = connection.execute("DELETE FROM cache WHERE key GLOB ?", (prefix + "*",))
            deleted += cursor.rowcount
        return deleted
