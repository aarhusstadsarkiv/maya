import json
import sqlite3
import time
import typing
from pathlib import Path

from maya.cache import CacheConfig, RECORD_PREFIX, RESOURCE_PREFIX, record_key
from maya.core.dynamic_settings import settings
from maya.core.logging import get_log
from maya.database.cache import DatabaseCache
from maya.database.connection import DatabaseConnection


config = CacheConfig.from_settings(settings)
PROXY_CACHE_EXPIRE = config.records
RESOURCE_CACHE_EXPIRE = config.resources
log = get_log()
database_url = config.database
dedicated_cache = config.dedicated
database_connection = DatabaseConnection(database_url)


def cache_lifetime(key: str) -> int | None:
    if key.startswith(RESOURCE_PREFIX):
        return RESOURCE_CACHE_EXPIRE
    return PROXY_CACHE_EXPIRE


async def proxy_cache_get(key: str) -> typing.Any:
    ttl = cache_lifetime(key)
    if not database_url or ttl is None:
        return None

    try:
        if dedicated_cache and not Path(database_url).exists():
            return None
        async with database_connection.transaction_scope_async() as connection:
            return await DatabaseCache(connection).get(key, expire_in=ttl)
    except (OSError, sqlite3.Error, ValueError):
        log.warning("Could not read the proxy cache", exc_info=True)
        return None


async def proxy_cache_set(key: str, data: typing.Any) -> None:
    ttl = cache_lifetime(key)
    if not database_url or ttl is None:
        return None

    try:
        async with database_connection.write_transaction_scope_async() as connection:
            if dedicated_cache:
                await connection.execute(
                    "CREATE TABLE IF NOT EXISTS cache (id INTEGER PRIMARY KEY, key TEXT UNIQUE, value TEXT, unix_timestamp INTEGER)"
                )
                await connection.execute("CREATE INDEX IF NOT EXISTS idx_cache_unix_timestamp ON cache (unix_timestamp)")
                if ttl > 0:
                    prefix = RESOURCE_PREFIX if key.startswith(RESOURCE_PREFIX) else RECORD_PREFIX
                    # Bound cleanup work per write, even after a long idle period.
                    await connection.execute(
                        "DELETE FROM cache WHERE key IN "
                        "(SELECT key FROM cache INDEXED BY idx_cache_unix_timestamp "
                        "WHERE unix_timestamp <= ? AND key GLOB ? LIMIT 100)",
                        (int(time.time()) - ttl, prefix + "*"),
                    )
            await DatabaseCache(connection).set(key, data)
    except sqlite3.Error:
        log.warning("Could not update the proxy cache", exc_info=True)


def proxy_record_cache_key(record_id: str) -> str:
    return record_key(record_id)


def proxy_records_cache_key(query_params_before_search: list) -> str:
    normalized_params = [[str(key), str(value)] for key, value in query_params_before_search]
    return "proxy_records:" + json.dumps(normalized_params, sort_keys=False, separators=(",", ":"))
